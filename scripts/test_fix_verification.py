"""
【闭环加分项】修复验证用例：把被测系统切到"修复模式"，
验证 BUG-001/002/003 三个业务约束已正确实现。

与 scripts/test_defects.py（缺陷模式，预期失败）形成 "发现→修复→回归" 闭环。
每个用例执行完自动切回缺陷模式，不影响原有缺陷报告。
"""
import allure
import pytest

from utils import ApiClient
from utils.db_util import DBUtil


@allure.feature("缺陷修复验证（发现→修复→回归闭环）")
class TestFixVerification:
    """切换到修复模式，验证三处业务约束均生效。"""

    def setup_method(self):
        self.api = ApiClient()
        # 切到修复模式
        self.api.put("/test/defect_mode", json={"defect_mode": False})
        self.api.reset_data()
        self.api.login("teacher01", "123456")
        with allure.step("测试前：切换被测系统到修复模式"):
            mode = self.api.get("/test/defect_mode")["data"]
            assert mode["defect_mode"] is False
            allure.attach(str(mode), name="当前模式", attachment_type=allure.attachment_type.TEXT)

    def teardown_method(self):
        # 关键：恢复缺陷模式，保证缺陷用例仍能复现
        self.api.put("/test/defect_mode", json={"defect_mode": True})
        self.api.reset_data()

    @allure.title("FIX-001 - 已发布试卷修改题目已被禁止")
    @allure.issue("BUG-001")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_fix_001_published_paper_locked(self):
        with allure.step("确认试卷1为已发布状态"):
            detail = self.api.get("/exam_paper/detail?paper_id=1")["data"]
            assert detail["paper"]["status"] == 1

        with allure.step("尝试向已发布试卷加题（修复后应被拒绝）"):
            result = self.api.post("/exam_paper/add_question", json={
                "paper_id": 1, "question_id": 2, "score": 10,
            })
            allure.attach(str(result), name="接口返回", attachment_type=allure.attachment_type.TEXT)
            assert result["code"] != 0
            assert "已发布试卷禁止修改题目" in result["message"]

        with allure.step("数据库断言：试卷题目未被改动"):
            rel = DBUtil.query_one(
                "SELECT COUNT(*) c FROM paper_question_rel WHERE paper_id=1")
            assert rel["c"] == 3, "已发布试卷题目数应保持 3 不变"

    @allure.title("FIX-002 - 被试卷引用的试题删除已被禁止")
    @allure.issue("BUG-002")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_fix_002_referenced_question_protected(self):
        with allure.step("确认试题1被试卷1引用"):
            rel = DBUtil.query_one(
                "SELECT COUNT(*) c FROM paper_question_rel WHERE paper_id=1 AND question_id=1")
            assert rel["c"] == 1

        with allure.step("尝试删除被引用的试题1（修复后应被拒绝）"):
            result = self.api.delete("/question/del?question_id=1")
            allure.attach(str(result), name="接口返回", attachment_type=allure.attachment_type.TEXT)
            assert result["code"] != 0
            assert "该试题已被试卷引用，禁止删除" in result["message"]

        with allure.step("数据库断言：试题1与关联关系仍在"):
            q = DBUtil.query_one("SELECT id FROM question WHERE id=1")
            rel = DBUtil.query_one(
                "SELECT COUNT(*) c FROM paper_question_rel WHERE question_id=1")
            assert q is not None and rel["c"] >= 1

    @allure.title("FIX-003 - 考试超时提交已被禁止")
    @allure.issue("BUG-003")
    @allure.severity(allure.severity_level.BLOCKER)
    def test_fix_003_expired_submit_blocked(self):
        with allure.step("学生进入考试获取记录"):
            self.api.login("student01", "123456")
            start = self.api.get("/exam/start?paper_id=1")
            rid = start["data"]["exam_record_id"]

        with allure.step("把截止时间改为过去（模拟超时）"):
            self.api.post("/test/force_expire")
            expired = DBUtil.query_one(
                "SELECT expire_time FROM exam_record WHERE id=%s", (rid,))
            assert str(expired["expire_time"]).startswith("2020")

        with allure.step("超时后提交（修复后应被拒绝）"):
            result = self.api.post("/exam/submit", json={
                "exam_record_id": rid, "answers": {"1": 0, "2": [0, 1, 2], "3": 0},
            })
            allure.attach(str(result), name="接口返回", attachment_type=allure.attachment_type.TEXT)
            assert result["code"] != 0
            assert "考试时间已结束" in result["message"]

        with allure.step("数据库断言：未生成成绩"):
            record = DBUtil.query_one(
                "SELECT score, submit_time FROM exam_record WHERE id=%s", (rid,))
            assert record["submit_time"] is None, "超时提交不应写入成绩"
