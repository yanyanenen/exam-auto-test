"""
在线考试系统 - 测试靶场后端（FastAPI + MySQL 业务数据库）
==========================================================
统一返回格式: {"code": 0, "message": "ok", "data": {...}}
认证方式: Authorization: Bearer <token>  (简易 JWT, HS256)
Swagger 文档: /docs

【两层数据库，请勿混淆】
1. 本文件 = 被测系统业务后端，连接 MySQL(exam_db) 读写试题/试卷/成绩【业务必须】
2. utils/db_util.py = 自动化测试脚本工具，独立连接同一个库做数据层校验【加分项】

【测试靶场说明】故意保留 3 个业务缺陷：
  BUG-001: 已发布试卷仍可通过接口增删题目（应禁止）
  BUG-002: 被试卷引用的试题仍可被删除（应禁止）
  BUG-003: 考试提交接口未校验服务端截止时间（应禁止）
【安全说明】本系统为教学测试靶场，用户密码以明文存储、SECRET 为固定测试密钥；
  /api/test/* 测试辅助接口仅在 EXAM_TEST_MODE != 0 时注册，部署到非测试环境时
  设置 EXAM_TEST_MODE=0 即可使全部测试接口返回 404。
"""
import base64
import copy
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

# ---------------------------------------------------------------------------
# 全局配置
# ---------------------------------------------------------------------------
SECRET = b"exam-auto-test-hs256-secret"
TOKEN_TTL = 86400
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(exist_ok=True)

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # 统一读取 config.yaml（环境变量可覆盖）
from backend.config import database as db_config  # 业务数据库连接（backend/config/database.py）

# 缺陷模式开关：True=保留植入缺陷；False=启用业务约束（修复后行为）
# 可通过 /api/test/defect_mode 接口在运行时切换
DEFECT_MODE = config.DEFECT_MODE
# 测试辅助接口开关：非测试环境设置 EXAM_TEST_MODE=0 后 /api/test/* 全部返回 404
TEST_MODE = os.getenv("EXAM_TEST_MODE", "1") != "0"


def require_test_mode():
    if not TEST_MODE:
        raise HTTPException(status_code=404, detail="Not Found")

# 启动时确保库表存在
db_config.init_db()

app = FastAPI(title="在线考试系统(测试靶场)", version="2.0.0-mysql")


# ---------------------------------------------------------------------------
# 业务数据库访问层（被测系统自身读写，不是测试脚本）
# 连接与建表逻辑在 backend/config/database.py
# ---------------------------------------------------------------------------
def db():
    return db_config.get_conn()


def q(sql, params=None, fetch="all"):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch == "all":
                return cur.fetchall()
            if fetch == "one":
                return cur.fetchone()
            return cur.lastrowid
    finally:
        conn.close()


def rows(sql, params=None):
    return q(sql, params, "all")


def row(sql, params=None):
    return q(sql, params, "one")


def exec_sql(sql, params=None):
    return q(sql, params, "none")


def jdump(value):
    return json.dumps(value, ensure_ascii=False)


def jload(value, default=None):
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    return json.loads(value)


def dt(value):
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, datetime) else value


# ---------------------------------------------------------------------------
# 种子数据：每次 /api/test/reset 重置整个数据库
# ---------------------------------------------------------------------------
def reset_db():
    """重置数据（种子数据定义在 backend/config/database.py）。"""
    conn = db()
    try:
        db_config.reset_seed(conn)
    finally:
        conn.close()


def fmt_question(x):
    return {
        "id": x["id"], "question_type": x["question_type"], "title": x["title"],
        "options": jload(x["options"], []), "answer": jload(x["answer"]),
        "analysis": x["analysis"], "difficulty": x["difficulty"],
    }


def fmt_paper(x):
    return {
        "id": x["id"], "paper_name": x["paper_name"], "exam_duration": x["exam_duration"],
        "total_score": x["total_score"], "start_time": dt(x["start_time"]),
        "end_time": dt(x["end_time"]), "status": x["status"],
    }


def score_sum(paper_id):
    r = row("SELECT COALESCE(SUM(score),0) s FROM paper_question_rel WHERE paper_id=%s", (paper_id,))
    return r["s"]


def question_count(paper_id):
    r = row("SELECT COUNT(*) c FROM paper_question_rel WHERE paper_id=%s", (paper_id,))
    return r["c"]


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def ok(data=None, message="ok"):
    return {"code": 0, "message": message, "data": data if data is not None else {}}


def fail(message, code=1):
    return {"code": code, "message": message, "data": {}}


def b64e(raw: bytes) -> bytes:
    return base64.urlsafe_b64encode(raw).rstrip(b"=")


def b64d(raw: bytes) -> bytes:
    return base64.urlsafe_b64decode(raw + b"=" * (-len(raw) % 4))


def make_token(user: dict) -> str:
    header = b64e(b'{"alg":"HS256","typ":"JWT"}')
    payload = b64e(json.dumps({
        "user_id": user["id"], "username": user["username"],
        "role": user["role"], "exp": time.time() + TOKEN_TTL,
    }).encode())
    sig = b64e(hmac.new(SECRET, header + b"." + payload, hashlib.sha256).digest())
    return (header + b"." + payload + b"." + sig).decode()


def parse_token(token: str) -> Optional[dict]:
    try:
        header, payload, sig = token.encode().split(b".")
        expected = b64e(hmac.new(SECRET, header + b"." + payload, hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(b64d(payload))
        if data.get("exp", 0) < time.time():
            return None
        return data
    except Exception:
        return None


def current_user(request: Request) -> Optional[dict]:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    claims = parse_token(auth[7:])
    if not claims:
        return None
    return row("SELECT * FROM user WHERE id=%s", (claims["user_id"],))


def require_role(request: Request, *roles):
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="未登录或 token 失效")
    if user["role"] not in roles:
        raise HTTPException(status_code=403, detail="无权限访问")
    return user


# ---------------------------------------------------------------------------
# 1. 用户与权限
# ---------------------------------------------------------------------------
@app.post("/api/user/login")
def login(body: dict):
    username, password = body.get("username", ""), body.get("password", "")
    user = row("SELECT * FROM user WHERE username=%s", (username,))
    if not user or user["password"] != password:
        return fail("用户名或密码错误")
    if not user["enabled"]:
        return fail("账号已停用，请联系管理员")
    return ok({"token": make_token(user), "role": user["role"],
               "user_id": user["id"], "username": user["username"]})


@app.post("/api/user/logout")
def logout(request: Request):
    require_role(request, "student", "teacher", "admin")
    return ok()


@app.get("/api/user/current")
def user_current(request: Request):
    user = current_user(request)
    return ok({"user_id": user["id"], "username": user["username"],
               "role": user["role"]}) if user else fail("未登录")


# ---------------------------------------------------------------------------
# 2. 题库试题管理
# ---------------------------------------------------------------------------
@app.get("/api/question/list")
def question_list(page: int = 1, page_size: int = 10,
                  question_type: str = "", keyword: str = ""):
    where, params = "1=1", []
    if question_type:
        where += " AND question_type=%s"
        params.append(question_type)
    if keyword:
        where += " AND title LIKE %s"
        params.append(f"%{keyword}%")
    total = row(f"SELECT COUNT(*) c FROM question WHERE {where}", params)["c"]
    items = rows(
        f"SELECT * FROM question WHERE {where} ORDER BY id LIMIT %s OFFSET %s",
        params + [page_size, (page - 1) * page_size])
    return ok({"total": total, "list": [fmt_question(x) for x in items]})


@app.get("/api/question/detail")
def question_detail(question_id: int):
    x = row("SELECT * FROM question WHERE id=%s", (question_id,))
    return ok(fmt_question(x)) if x else fail("试题不存在")


@app.post("/api/question/add")
def question_add(request: Request, body: dict):
    require_role(request, "teacher")
    title = (body.get("title") or "").strip()
    qtype = body.get("question_type", "single")
    options = body.get("options") or []
    answer = body.get("answer")
    analysis = body.get("analysis", "")
    if not title or len(title) > 500:
        return fail("题干长度必须为 1-500 字")
    if any(not str(o).strip() for o in options):
        return fail("选项不得为空")
    if len(set(map(str, options))) != len(options):
        return fail("选项不得重复")
    if qtype == "single" and (not isinstance(answer, int) or answer < 0 or answer >= len(options)):
        return fail("单选题必须恰好 1 个正确答案")
    if qtype == "multiple":
        if not isinstance(answer, list) or len(answer) < 2 or len(answer) >= len(options):
            return fail("多选题至少 2 个答案且不能全选")
    if qtype == "judge" and answer not in (0, 1):
        return fail("判断题答案只能为正确或错误")
    if len(analysis) > 200:
        return fail("解析不能超过 200 字")
    qid = exec_sql(
        "INSERT INTO question(question_type,title,options,answer,analysis,difficulty) "
        "VALUES(%s,%s,%s,%s,%s,%s)",
        (qtype, title, jdump(options), jdump(answer), analysis, body.get("difficulty", "medium")))
    return ok({"question_id": qid})


@app.put("/api/question/update")
def question_update(request: Request, body: dict):
    require_role(request, "teacher")
    q = row("SELECT * FROM question WHERE id=%s", (body.get("question_id"),))
    if not q:
        return fail("试题不存在")
    referenced = row("SELECT 1 FROM paper_question_rel WHERE question_id=%s", (q["id"],)) is not None
    allowed = ("analysis", "difficulty") if referenced else (
        "title", "options", "answer", "analysis", "difficulty", "question_type")
    for key in allowed:
        if key in body:
            value = jdump(body[key]) if key in ("options", "answer") else body[key]
            exec_sql(f"UPDATE question SET {key}=%s WHERE id=%s", (value, q["id"]))
    return ok({"question_id": q["id"]})


@app.delete("/api/question/del")
def question_del(request: Request, question_id: int):
    require_role(request, "teacher")
    if not row("SELECT 1 FROM question WHERE id=%s", (question_id,)):
        return fail("试题不存在")
    # BUG-002: 缺陷模式省略引用校验；修复模式启用"被引用禁止删除"
    if not DEFECT_MODE and row(
            "SELECT 1 FROM paper_question_rel WHERE question_id=%s", (question_id,)):
        return fail("该试题已被试卷引用，禁止删除")
    exec_sql("DELETE FROM question WHERE id=%s", (question_id,))
    exec_sql("DELETE FROM paper_question_rel WHERE question_id=%s", (question_id,))
    return ok()


@app.post("/api/question/batch_del")
def question_batch_del(request: Request, body: dict):
    require_role(request, "teacher")
    ids = body.get("ids", [])
    if not ids:
        return fail("请至少选择一条试题")
    for qid in ids:
        question_del(request, qid)
    return ok()


# ---------------------------------------------------------------------------
# 3. 试卷组卷管理
# ---------------------------------------------------------------------------
@app.post("/api/exam_paper/create")
def paper_create(request: Request, body: dict):
    require_role(request, "teacher")
    name = (body.get("paper_name") or "").strip()
    if not name or len(name) > 50:
        return fail("试卷名称必填且不超过 50 字")
    duration, total_score = body.get("exam_duration"), body.get("total_score")
    if not isinstance(duration, int) or not 1 <= duration <= 180:
        return fail("考试时长必须为 1-180 分钟整数")
    if not isinstance(total_score, int) or not 1 <= total_score <= 1000:
        return fail("试卷总分必须为 1-1000")
    try:
        start = datetime.fromisoformat(body["start_time"])
        end = datetime.fromisoformat(body["end_time"])
        if end <= start:
            return fail("结束时间必须晚于开始时间")
    except Exception:
        return fail("时间格式不合法")
    pid = exec_sql(
        "INSERT INTO exam_paper(paper_name,exam_duration,total_score,start_time,end_time,status) "
        "VALUES(%s,%s,%s,%s,%s,0)",
        (name, duration, total_score, body["start_time"], body["end_time"]))
    return ok({"paper_id": pid})


@app.post("/api/exam_paper/add_question")
def paper_add_question(request: Request, body: dict):
    require_role(request, "teacher")
    pid, qid, score = body.get("paper_id"), body.get("question_id"), body.get("score")
    if not row("SELECT 1 FROM exam_paper WHERE id=%s", (pid,)):
        return fail("试卷不存在")
    # BUG-001: 缺陷模式省略状态校验；修复模式禁止已发布试卷增删题
    if not DEFECT_MODE:
        paper = row("SELECT status FROM exam_paper WHERE id=%s", (pid,))
        if paper and paper["status"] == 1:
            return fail("已发布试卷禁止修改题目")
    if not row("SELECT 1 FROM question WHERE id=%s", (qid,)):
        return fail("试题不存在")
    if row("SELECT 1 FROM paper_question_rel WHERE paper_id=%s AND question_id=%s", (pid, qid)):
        return fail("同一题不能重复加入")
    if not isinstance(score, int) or score <= 0:
        return fail("分值必须为正整数")
    exec_sql("INSERT INTO paper_question_rel(paper_id,question_id,score) VALUES(%s,%s,%s)",
             (pid, qid, score))
    return ok({"paper_id": pid, "question_id": qid, "score": score})


@app.delete("/api/exam_paper/remove_question")
def paper_remove_question(request: Request, paper_id: int, question_id: int):
    require_role(request, "teacher")
    # BUG-001 修复：非缺陷模式下禁止对已发布试卷删题
    if not DEFECT_MODE:
        paper = row("SELECT status FROM exam_paper WHERE id=%s", (paper_id,))
        if paper and paper["status"] == 1:
            return fail("已发布试卷禁止修改题目")
    cur = exec_sql("DELETE FROM paper_question_rel WHERE paper_id=%s AND question_id=%s",
                   (paper_id, question_id))
    return ok({"removed": cur})


@app.put("/api/exam_paper/status")
def paper_status(request: Request, body: dict):
    require_role(request, "teacher")
    pid, status = body.get("paper_id"), body.get("status")
    paper = row("SELECT * FROM exam_paper WHERE id=%s", (pid,))
    if not paper:
        return fail("试卷不存在")
    if status == 1:
        if question_count(pid) < 1:
            return fail("至少选择 1 题")
        total = score_sum(pid)
        if total != paper["total_score"]:
            return fail(f"题目总分与试卷总分不一致（当前 {total} 分）")
    exec_sql("UPDATE exam_paper SET status=%s WHERE id=%s", (status, pid))
    return ok({"paper_id": pid, "status": status})


@app.get("/api/exam_paper/list")
def paper_list(page: int = 1, page_size: int = 10, status: int = -1, keyword: str = ""):
    where, params = "1=1", []
    if status >= 0:
        where += " AND status=%s"
        params.append(status)
    if keyword:
        where += " AND paper_name LIKE %s"
        params.append(f"%{keyword}%")
    total = row(f"SELECT COUNT(*) c FROM exam_paper WHERE {where}", params)["c"]
    items = rows(f"SELECT * FROM exam_paper WHERE {where} ORDER BY id LIMIT %s OFFSET %s",
                 params + [page_size, (page - 1) * page_size])
    return ok({"total": total, "list": [fmt_paper(x) for x in items]})


@app.get("/api/exam_paper/detail")
def paper_detail(paper_id: int):
    p = row("SELECT * FROM exam_paper WHERE id=%s", (paper_id,))
    if not p:
        return fail("试卷不存在")
    items = rows(
        "SELECT q.*, r.score FROM paper_question_rel r JOIN question q ON q.id=r.question_id "
        "WHERE r.paper_id=%s ORDER BY q.id", (paper_id,))
    questions = [{**fmt_question(x), "score": x["score"]} for x in items]
    return ok({"paper": fmt_paper(p), "questions": questions, "score_sum": score_sum(paper_id)})


@app.delete("/api/exam_paper/del")
def paper_del(request: Request, paper_id: int):
    require_role(request, "teacher")
    p = row("SELECT * FROM exam_paper WHERE id=%s", (paper_id,))
    if not p:
        return fail("试卷不存在")
    if p["status"] == 1:
        return fail("已发布的试卷禁止删除")
    if row("SELECT 1 FROM exam_record WHERE paper_id=%s", (paper_id,)):
        return fail("已有考试记录的试卷禁止删除")
    exec_sql("DELETE FROM exam_paper WHERE id=%s", (paper_id,))
    exec_sql("DELETE FROM paper_question_rel WHERE paper_id=%s", (paper_id,))
    return ok()


# ---------------------------------------------------------------------------
# 4. 在线考试作答
# ---------------------------------------------------------------------------
@app.get("/api/student/paper_list")
def student_paper_list(request: Request):
    user = require_role(request, "student")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    items = rows(
        "SELECT * FROM exam_paper WHERE status=1 AND start_time<=%s AND end_time>=%s "
        "AND id NOT IN (SELECT paper_id FROM exam_record WHERE user_id=%s)",
        (now, now, user["id"]))
    return ok([fmt_paper(x) for x in items])


@app.get("/api/exam/start")
def exam_start(request: Request, paper_id: int):
    user = require_role(request, "student")
    p = row("SELECT * FROM exam_paper WHERE id=%s", (paper_id,))
    if not p or p["status"] != 1:
        return fail("该试卷未发布或已下架")
    now = datetime.now()
    if now < p["start_time"] or now > p["end_time"]:
        return fail("该试卷不在考试时间内")
    if row("SELECT 1 FROM exam_record WHERE user_id=%s AND paper_id=%s", (user["id"], paper_id)):
        return fail("你已参加过该考试")
    expire = now + timedelta(minutes=p["exam_duration"])
    rid = exec_sql(
        "INSERT INTO exam_record(user_id,paper_id,expire_time) VALUES(%s,%s,%s)",
        (user["id"], paper_id, expire.strftime("%Y-%m-%d %H:%M:%S")))
    items = rows(
        "SELECT q.id question_id,q.question_type,q.title,q.options,r.score "
        "FROM paper_question_rel r JOIN question q ON q.id=r.question_id "
        "WHERE r.paper_id=%s ORDER BY q.id", (paper_id,))
    questions = [{
        "question_id": x["question_id"], "question_type": x["question_type"],
        "title": x["title"], "options": jload(x["options"], []), "score": x["score"],
    } for x in items]
    return ok({"exam_record_id": rid, "expire_time": expire.isoformat(), "questions": questions})


@app.post("/api/exam/submit")
def exam_submit(request: Request, body: dict):
    user = require_role(request, "student")
    rid, answers = body.get("exam_record_id"), body.get("answers", {})
    rec = row("SELECT * FROM exam_record WHERE id=%s", (rid,))
    if not rec or rec["user_id"] != user["id"]:
        return fail("考试记录不存在")
    if rec["submit_time"] is not None:
        return fail("该试卷已提交，请勿重复提交")
    # BUG-003 修复：非缺陷模式下，服务端强校验截止时间
    if not DEFECT_MODE and rec["expire_time"] and datetime.now() > rec["expire_time"]:
        return fail("考试时间已结束，无法提交")
    items = rows(
        "SELECT q.*, r.score FROM paper_question_rel r JOIN question q ON q.id=r.question_id "
        "WHERE r.paper_id=%s", (rec["paper_id"],))
    score = 0
    for q in items:
        ans = answers.get(str(q["id"]))
        if ans is None:
            continue
        correct = jload(q["answer"])
        if q["question_type"] == "multiple":
            if isinstance(ans, list) and sorted(ans) == sorted(correct):
                score += q["score"]
        elif ans == correct:
            score += q["score"]
    exec_sql(
        "UPDATE exam_record SET score=%s,submit_time=NOW(),answers=%s WHERE id=%s",
        (score, jdump(answers), rid))
    return ok({"score": score, "exam_record_id": rid})


@app.get("/api/student/my_score")
def student_scores(request: Request):
    user = require_role(request, "student")
    items = rows(
        "SELECT p.paper_name,r.score,r.submit_time FROM exam_record r "
        "JOIN exam_paper p ON p.id=r.paper_id "
        "WHERE r.user_id=%s AND r.score IS NOT NULL ORDER BY r.id DESC", (user["id"],))
    return ok([{"paper_name": x["paper_name"], "score": x["score"],
                "submit_time": dt(x["submit_time"])} for x in items])


@app.get("/api/teacher/score_list")
def teacher_scores(request: Request, paper_id: int):
    require_role(request, "teacher")
    items = rows(
        "SELECT u.username,r.score,r.submit_time FROM exam_record r "
        "JOIN user u ON u.id=r.user_id WHERE r.paper_id=%s AND r.score IS NOT NULL",
        (paper_id,))
    return ok([{"username": x["username"], "score": x["score"],
                "submit_time": dt(x["submit_time"])} for x in items])


# ---------------------------------------------------------------------------
# 5. 管理员用户管理
# ---------------------------------------------------------------------------
@app.get("/api/admin/user/list")
def admin_user_list(request: Request):
    require_role(request, "admin")
    return ok([{"id": x["id"], "username": x["username"], "role": x["role"],
                "name": x["name"], "enabled": bool(x["enabled"])}
               for x in rows("SELECT * FROM user ORDER BY id")])


@app.post("/api/admin/user/add")
def admin_user_add(request: Request, body: dict):
    require_role(request, "admin")
    username, password, role = body.get("username", ""), body.get("password", ""), body.get("role", "")
    phone = body.get("phone", "")
    if not (4 <= len(username) <= 20 and username.isalnum()):
        return fail("用户名 4-20 位字母数字")
    if not 6 <= len(password) <= 20:
        return fail("密码 6-20 位")
    if row("SELECT 1 FROM user WHERE username=%s", (username,)):
        return fail("该用户名已存在")
    if phone and not (len(phone) == 11 and phone.isdigit()):
        return fail("手机号必须为 11 位数字")
    uid = exec_sql(
        "INSERT INTO user(username,password,role,name,phone,enabled) VALUES(%s,%s,%s,%s,%s,1)",
        (username, password, role, body.get("name", ""), phone))
    return ok({"user_id": uid})


@app.put("/api/admin/user/reset_pwd")
def admin_reset_pwd(request: Request, body: dict):
    require_role(request, "admin")
    if not row("SELECT 1 FROM user WHERE id=%s", (body.get("user_id"),)):
        return fail("用户不存在")
    exec_sql("UPDATE user SET password='123456' WHERE id=%s", (body.get("user_id"),))
    return ok()


# ---------------------------------------------------------------------------
# 测试数据重置接口（供自动化测试 setup/teardown 使用）
# ---------------------------------------------------------------------------
@app.post("/api/test/reset")
def test_reset():
    require_test_mode()
    reset_db()
    return ok({"message": "测试数据已重置(MySQL)"})


@app.get("/api/test/snapshot")
def test_snapshot():
    require_test_mode()
    return ok({
        "user": rows("SELECT * FROM user"),
        "question": rows("SELECT * FROM question"),
        "exam_paper": rows("SELECT * FROM exam_paper"),
        "paper_question_rel": rows("SELECT * FROM paper_question_rel"),
        "exam_record": rows("SELECT * FROM exam_record"),
    })


@app.post("/api/test/force_expire")
def test_force_expire():
    require_test_mode()
    """测试辅助：把所有考试记录截止时间改为过去，验证 BUG-003。"""
    cur = exec_sql("UPDATE exam_record SET expire_time='2020-01-01 00:00:00'")
    return ok({"expired": cur})


@app.get("/api/test/defect_mode")
def get_defect_mode():
    require_test_mode()
    """查询当前缺陷模式。"""
    return ok({"defect_mode": DEFECT_MODE})


@app.put("/api/test/defect_mode")
def set_defect_mode(body: dict):
    require_test_mode()
    """运行时切换缺陷模式：true=保留缺陷；false=启用修复后的业务约束。"""
    global DEFECT_MODE
    mode = body.get("defect_mode")
    if not isinstance(mode, bool):
        return fail("defect_mode 必须为布尔值")
    DEFECT_MODE = mode
    return ok({"defect_mode": DEFECT_MODE,
               "message": "缺陷模式" if mode else "修复模式（业务约束已启用）"})


# ---------------------------------------------------------------------------
# 静态页面（前端 UI）
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/{page_name}.html")
def html_page(page_name: str):
    path = STATIC_DIR / f"{page_name}.html"
    if path.exists():
        return FileResponse(path)
    return JSONResponse(status_code=404, content=fail("页面不存在"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
