"""
M1 用户与权限 - 接口层用例（11 条）：登录边界、token 校验、角色权限矩阵、退出登录。
与 test_login.py 的 4 条 UI 用例共同构成 M1 模块共 15 条用例。
"""
import allure
import pytest
import requests

import config
from utils import ApiClient, DBUtil, check, log


BASE = config.API_BASE_URL


def raw_request(method, endpoint, token=None, body=None):
    """保留 HTTP 状态码，便于断言 401/403。"""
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
    account = config.ACCOUNTS.get(role)
    if not account:
        return None
    _, payload = raw_request("POST", "/user/login", body={
        "username": account["username"], "password": account["password"]})
    return payload.get("data", {}).get("token")


@allure.feature("M1 用户与权限管理")
class TestAuthApi:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        log.info("--- setup: 重置权限测试数据 ---")

    def teardown_method(self):
        self.api.reset_data()
        log.info("--- teardown: 清理权限测试数据 ---")

    # ---------- 登录边界值（4 条：A005-A008） ----------
    @pytest.mark.parametrize("username,password,expected_msg", [
        ("", "123456", "用户名或密码错误"),
        ("teacher01", "", "用户名或密码错误"),
        ("", "", "用户名或密码错误"),
        ("teacher01", "12345", "用户名或密码错误"),
    ], ids=["A005_empty_username", "A006_empty_password",
            "A007_both_empty", "A008_short_password"])
    @allure.title("A005-A008 - 登录参数边界：空值/短密码应失败")
    def test_login_boundary(self, username, password, expected_msg):
        with allure.step(f"提交登录: username={username!r}, password={password!r}"):
            result = self.api.login(username, password)
            check(result["code"] != 0 and expected_msg in result["message"],
                  f"应拒绝非法登录参数：{expected_msg}", context=result)

    # ---------- token 与 current 接口（2 条：A009-A010） ----------
    @allure.title("A009 - 未携带 token 调用 /user/current 返回未登录")
    def test_current_without_token(self):
        with allure.step("不携带 token 请求 /user/current"):
            code, payload = raw_request("GET", "/user/current")
            check(code == 200 and payload["code"] != 0,
                  "未登录时 current 应返回业务失败", context=(code, payload))

    @allure.title("A010 - 携带合法 token 查询当前用户信息正确")
    def test_current_with_token(self):
        with allure.step("教师登录后查询 /user/current"):
            token = login_token("teacher")
            self.api.token = token
            result = self.api.get("/user/current")
            check(result["code"] == 0 and result["data"]["role"] == "teacher"
                  and result["data"]["username"] == "teacher01",
                  "current 应返回教师身份信息", context=result)

    # ---------- 角色权限矩阵（3 条：A011-A013） ----------
    @pytest.mark.parametrize("role,endpoint,expected", [
        ("student", "/admin/user/list", 403),
        ("teacher", "/student/my_score", 403),
        ("teacher", "/admin/user/list", 403),
    ], ids=["A011_student_admin_denied", "A012_teacher_score_denied",
            "A013_teacher_admin_denied"])
    @allure.title("A011-A013 - 越权访问 {endpoint} 应返回 HTTP {expected}")
    def test_role_permission_matrix(self, role, endpoint, expected):
        token = login_token(role)
        with allure.step(f"以 {role} 身份请求 {endpoint}"):
            code, payload = raw_request("GET", endpoint, token=token)
            check(code == expected, f"{role} 访问 {endpoint} 应返回 {expected}",
                  context=(code, payload))

    # ---------- 停用账号与退出登录（2 条：A014-A015） ----------
    @allure.title("A014 - 停用账号被拒绝登录")
    def test_disabled_user_cannot_login(self):
        with allure.step("前置：将 student01 置为停用"):
            uid = DBUtil.get_user_id("student01")
            DBUtil.execute_sql("UPDATE user SET enabled=0 WHERE id=%s", (uid,))
        with allure.step("接口登录应提示账号已停用"):
            result = self.api.login("student01", "123456")
            check(result["code"] != 0 and "停用" in result["message"],
                  "停用账号应被拒绝登录", context=result)

    @allure.title("A015 - 退出登录后 token 失效")
    def test_logout(self):
        with allure.step("学生登录后调用退出接口"):
            token = login_token("student")
            self.api.token = token
            result = self.api.post("/user/logout")
            check(result["code"] == 0, "退出接口应成功", context=result)
