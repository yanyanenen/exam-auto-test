"""
数据驱动测试：从 data/cases/*.yaml 读取用例，覆盖三大模块。
- 用例完全外置（正常 / 异常 / 边界值 / 权限），脚本不含硬编码测试数据
- 每条用例：setup 重置数据 → 按角色登录 → 执行前置条件 → 调用接口 →
  断言业务码/提示 → 【数据库断言】→ teardown 清理
- 支持占位符：@LAST_RECORD@ / @OTHER_RECORD@ / @MODE_DEPENDENT@
"""
import copy

import allure
import pytest
import requests

import config
from utils import ApiClient, DBUtil, check, read_json, log

BASE = config.API_BASE_URL


def load_cases(filename):
    import yaml
    from pathlib import Path
    path = Path(config.DATA_DIR) / "cases" / filename
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["cases"]


QUESTION_CASES = load_cases("question_cases.yaml")
EXAM_CASES = load_cases("exam_cases.yaml")
SCORE_CASES = load_cases("score_cases.yaml")
ALL_CASES = [
    ("题库管理", q) for q in QUESTION_CASES
] + [
    ("在线考试", e) for e in EXAM_CASES
] + [
    ("成绩管理", s) for s in SCORE_CASES
]
IDS = [f"{c['case_id']}_{c['title']}" for _, c in ALL_CASES]
# 数据驱动用例按其 YAML 来源动态归入对应业务模块，便于 Allure 按模块统计
MODULE_FEATURE = {
    "题库管理": "M2 题库试题管理",
    "在线考试": "M4 在线考试作答",
    "成绩管理": "M5 成绩管理",
}


def raw_request(method, endpoint, token=None, body=None):
    """直接发请求，保留 HTTP 状态码（便于断言 401/403）。"""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    kwargs = {"headers": headers, "timeout": 15}
    if body is not None:
        kwargs["json"] = body
    resp = requests.request(method, BASE + endpoint, **kwargs)
    try:
        payload = resp.json()
    except ValueError:
        payload = {"message": resp.text}
    return resp.status_code, payload


def login_token(role):
    """按角色登录拿 token；none 返回空。"""
    if role == "none":
        return None
    account = config.ACCOUNTS[role]
    _, payload = raw_request("POST", "/user/login", body={
        "username": account["username"], "password": account["password"],
    })
    return payload.get("data", {}).get("token")


def apply_precondition(pre, ctx):
    """执行前置条件，把结果写入 ctx 供占位符替换。"""
    if not pre:
        return
    if pre == "start_exam_once":
        token = ctx["tokens"].get("student") or login_token("student")
        ctx["tokens"]["student"] = token
        _, payload = raw_request("GET", "/exam/start?paper_id=1", token=token)
        ctx["last_record_id"] = payload.get("data", {}).get("exam_record_id")
    elif pre == "submit_exam_once":
        token = ctx["tokens"].get("student") or login_token("student")
        ctx["tokens"]["student"] = token
        _, started = raw_request("GET", "/exam/start?paper_id=1", token=token)
        rid = started.get("data", {}).get("exam_record_id")
        raw_request("POST", "/exam/submit", token=token, body={
            "exam_record_id": rid,
            "answers": {"1": 0, "2": [0, 1, 2], "3": 0},
        })
        ctx["last_record_id"] = rid
    elif pre == "start_and_force_expire":
        token = ctx["tokens"].get("student") or login_token("student")
        ctx["tokens"]["student"] = token
        _, started = raw_request("GET", "/exam/start?paper_id=1", token=token)
        ctx["last_record_id"] = started.get("data", {}).get("exam_record_id")
        raw_request("POST", "/test/force_expire", token=token)
    elif pre == "other_student_start":
        # 用管理员创建一个辅助学生，进入考试产生"他人记录"
        admin_token = ctx["tokens"].get("admin") or login_token("admin")
        ctx["tokens"]["admin"] = admin_token
        raw_request("POST", "/admin/user/add", token=admin_token, body={
            "username": "student02", "password": "123456", "role": "student",
        })
        other_token = login_token("student")  # 占位：下面用 student02 登录
        _, payload = raw_request("POST", "/user/login", body={
            "username": "student02", "password": "123456",
        })
        other_token = payload.get("data", {}).get("token")
        _, started = raw_request("GET", "/exam/start?paper_id=1", token=other_token)
        ctx["other_record_id"] = started.get("data", {}).get("exam_record_id")


def resolve_body(body, ctx):
    """替换请求体中的占位符与重复字符标记。"""
    body = copy.deepcopy(body)
    for key in list(body):
        if key.startswith("_"):
            continue
    repeat_title = body.pop("_repeat_title", None)
    repeat_analysis = body.pop("_repeat_analysis", None)
    if repeat_title:
        body["title"] = body.get("title", "") * repeat_title
    if repeat_analysis:
        body["analysis"] = body.get("analysis", "") * repeat_analysis
    for k, v in list(body.items()):
        if v == "@LAST_RECORD@":
            body[k] = ctx.get("last_record_id")
        elif v == "@OTHER_RECORD@":
            body[k] = ctx.get("other_record_id")
        elif isinstance(v, dict):
            for kk, vv in list(v.items()):
                if vv == "@LAST_RECORD@":
                    v[kk] = ctx.get("last_record_id")
                elif vv == "@OTHER_RECORD@":
                    v[kk] = ctx.get("other_record_id")
    return body


def current_defect_mode():
    _, payload = raw_request("GET", "/test/defect_mode")
    return payload.get("data", {}).get("defect_mode", True)


class TestDataDriven:
    """三大模块数据驱动用例：正常/异常/边界值/权限 + 数据库校验。
    Allure 报告里按 module 动态追加业务模块 feature，便于统计每模块用例数。"""

    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()

    def teardown_method(self):
        self.api.reset_data()

    @allure.title("{module} | {case_id} {title}")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.parametrize("module,case", ALL_CASES, ids=IDS)
    def test_case(self, module, case):
        # 追加业务模块 feature，令 Allure 按模块统计时包含数据驱动用例
        allure.dynamic.feature(MODULE_FEATURE[module])
        ctx = {"tokens": {}, "last_record_id": None, "other_record_id": None}
        expect_code = case["expect_code"]

        with allure.step(f"前置：重置数据 + 执行 {case.get('precondition', '无')}"):
            apply_precondition(case.get("precondition"), ctx)
            if expect_code == "@MODE_DEPENDENT@":
                expect_code = 0 if current_defect_mode() else 1

        role = case["role"]
        token = ctx["tokens"].get(role) or login_token(role)
        body = resolve_body(case["body"], ctx)

        with allure.step(f"调用接口 {case['method']} {case['endpoint']}（角色={role}）"):
            status, payload = raw_request(case["method"], case["endpoint"], token, body)
            allure.attach(
                f"HTTP {status}\n{payload}", name="接口响应",
                attachment_type=allure.attachment_type.TEXT,
            )
            log.info("[%s] %s -> HTTP %s, body=%s", case["case_id"], case["title"], status, payload)

        with allure.step("断言业务码/提示"):
            if expect_code in (401, 403):
                check(status == expect_code,
                      f"期望 HTTP {expect_code}，实际 {status}: {payload}", context=payload)
            else:
                check(status == 200, f"期望 HTTP 200，实际 {status}: {payload}", context=payload)
                check(payload.get("code") == expect_code,
                      f"期望 code={expect_code}，实际 {payload}", context=payload)
                if case.get("expect_message"):
                    # 错误提示在 message，查询结果可能在 data（如成绩列表中的用户名）
                    text = f"{payload.get('message', '')} {payload.get('data', '')}"
                    check(case["expect_message"] in text, f"提示不符：{payload}", context=text)

        db_check = case.get("db_check")
        if db_check:
            with allure.step("【数据层校验】直接查询 MySQL 核对"):
                sql = f"SELECT COUNT(*) c FROM {db_check['table']} WHERE {db_check['where']}"
                cnt = DBUtil.count(db_check["table"], db_check["where"])
                allure.attach(f"{sql}\ncount={cnt}", name="数据库校验",
                              attachment_type=allure.attachment_type.TEXT)
                log.info("[%s] DB check: %s -> %s", case["case_id"], sql, cnt)
                if "expect_exists" in db_check:
                    check((cnt > 0) == db_check["expect_exists"],
                          f"数据库校验失败：{sql}, count={cnt}", context=cnt)
                if "expect_count_min" in db_check:
                    check(cnt >= db_check["expect_count_min"],
                          f"count={cnt} 低于下限", context=cnt)
                if "expect_count_max" in db_check:
                    check(cnt <= db_check["expect_count_max"],
                          f"count={cnt} 超过上限", context=cnt)
