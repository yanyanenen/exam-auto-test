"""
缺陷验证用例：针对系统的 3 个真实业务缺陷编写。
【归类规则 - 请老师/评审注意】
  - 本文件用例在【缺陷模式 defect_mode=true（默认）】下【应当失败】，
    失败即成功复现缺陷，不是脚本写崩；失败截图/页面源码/数据库证据会自动嵌入 Allure。
  - 同一批场景在【修复模式 defect_mode=false】下由 test_fix_verification.py
    验证，届时应【全部通过】，形成"发现→修复→回归"闭环。
  - 因此 pytest -q 出现 3 failed 属于预期结果，构建不应据此判定项目失败。
缺陷清单见项目根目录《缺陷报告.md》。
"""
from datetime import datetime

import allure
import pytest

from page import ExamPage, QuestionPage
from utils import ApiClient, log, wait_until
from utils.db_util import DBUtil


@allure.feature("缺陷验证")
class TestDefects:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        self.api.login("teacher01", "123456")
        with allure.step("测试前：DBUtil 清理脏数据"):
            DBUtil.clean_test_data()

    def teardown_method(self):
        self.api.reset_data()

    @allure.title("BUG-001 已发布试卷仍可修改题目（应禁止）")
    @allure.issue("BUG-001")
    @allure.description("[BUG-001] 缺陷模式下按设计失败，证明已发布试卷仍可加题；修复模式由 test_fix_verification.py 的 FIX-001 验证")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.defect
    def test_bug_001_published_paper_editable(self, teacher_driver):
        """【缺陷模式应失败 / 修复模式应通过】
        预期：已发布试卷(status=1)调用加题接口应被拒绝。实际：成功加入。
        关联缺陷报告 BUG-001；修复后由 FIX-001 回归验证。"""
        with allure.step("确认试卷 1 状态为已发布"):
            detail = self.api.get("/exam_paper/detail?paper_id=1")["data"]
            assert detail["paper"]["status"] == 1

        with allure.step("新增一道试题用于加题"):
            added = self.api.post("/question/add", json={
                "question_type": "single", "title": "缺陷验证专用题",
                "options": ["A", "B"], "answer": 0, "analysis": "", "difficulty": "easy",
            })
            assert added["code"] == 0
            qid = added["data"]["question_id"]

        with allure.step("对已发布试卷执行加题（断言应被拒绝）"):
            before_rel = DBUtil.query_one(
                "SELECT COUNT(*) c FROM paper_question_rel WHERE paper_id=1")["c"]
            result = self.api.post("/exam_paper/add_question", json={
                "paper_id": 1, "question_id": qid, "score": 10,
            })
            log.error("BUG-001 实际返回: %s", result)
            assert result["code"] != 0, (
                f"[BUG-001] 已发布试卷仍可修改题目，接口返回: {result}"
            )

        with allure.step("数据库断言：已发布试卷题目数与总分不应变化"):
            after_rel = DBUtil.query_one(
                "SELECT COUNT(*) c, SUM(score) s FROM paper_question_rel WHERE paper_id=1")
            detail = self.api.get("/exam_paper/detail?paper_id=1")["data"]
            allure.attach(
                f"before_rel={before_rel}, after_rel={after_rel}, total_score={detail['paper']['total_score']}",
                name="BUG-001 数据库证据", attachment_type=allure.attachment_type.TEXT,
            )
            assert after_rel["c"] == before_rel, "[BUG-001] 已发布试卷的题目关联被修改"
            assert after_rel["s"] == detail["paper"]["total_score"], "[BUG-001] 题目总分与试卷总分不一致"

    @allure.title("BUG-002 被试卷引用的试题仍可删除（应禁止）")
    @allure.issue("BUG-002")
    @allure.description("[BUG-002] 缺陷模式下按设计失败，证明被引用试题仍可删除；修复模式由 test_fix_verification.py 的 FIX-002 验证")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.defect
    def test_bug_002_referenced_question_deletable(self, teacher_driver):
        """【缺陷模式应失败 / 修复模式应通过】
        预期：被试卷 1 引用的试题 1 删除应被拒绝。实际：删除成功。
        关联缺陷报告 BUG-002；修复后由 FIX-002 回归验证。"""
        with allure.step("确认试题 1 被试卷 1 引用（数据库层）"):
            before = DBUtil.query_one(
                "SELECT COUNT(*) c FROM paper_question_rel WHERE paper_id=1 AND question_id=1")
            assert before["c"] == 1, "前置条件：试卷1应引用试题1"

        with allure.step("UI 删除被引用的试题 1（断言应被拒绝）"):
            page = QuestionPage(teacher_driver)
            page.delete_question(1)
            msg = page.get_message()
            log.error("BUG-002 页面提示: %s", msg)
            assert "已被试卷引用" in msg, f"[BUG-002] 试题删除未被拦截，页面提示: {msg}"

        with allure.step("数据库断言：被引用试题及关联关系应完好"):
            q = DBUtil.query_one("SELECT id FROM question WHERE id=1")
            rel = DBUtil.query_one(
                "SELECT COUNT(*) c FROM paper_question_rel WHERE paper_id=1 AND question_id=1")
            allure.attach(
                f"question={q}, relation_count={rel['c']}", name="BUG-002 数据库证据",
                attachment_type=allure.attachment_type.TEXT,
            )
            assert q is not None and rel["c"] == 1, "[BUG-002] 被引用的试题已被删除"

    @allure.title("BUG-003 考试超时后仍可提交（应禁止）")
    @allure.issue("BUG-003")
    @allure.description("[BUG-003] 缺陷模式下按设计失败，证明考试超时后仍可提交；修复模式由 test_fix_verification.py 的 FIX-003 验证")
    @allure.severity(allure.severity_level.BLOCKER)
    @pytest.mark.defect
    def test_bug_003_expired_exam_submit_allowed(self, student_driver):
        """【缺陷模式应失败 / 修复模式应通过】
        预期：超过 expire_time 后提交应被拒绝。实际：仍能提交成功并获得分数。
        关联缺陷报告 BUG-003；修复后由 FIX-003 回归验证。"""
        page = ExamPage(student_driver)

        with allure.step("UI 学生进入考试"):
            page.start_exam(1)
            # 等待考试记录异步落库
            wait_until(
                lambda: DBUtil.query_one("SELECT id FROM exam_record LIMIT 1") or None,
                "考试记录落库",
                timeout=6,
            )

        with allure.step("接口辅助：把服务端考试截止时间改为过去"):
            self.api.post("/test/force_expire")

        with allure.step("数据库确认：考试记录已超时"):
            expired = DBUtil.query_one(
                "SELECT expire_time FROM exam_record ORDER BY id DESC LIMIT 1")
            log.error("BUG-003 数据库截止时间: %s", expired)
            expire = expired["expire_time"]
            expire_dt = (expire if isinstance(expire, datetime)
                         else datetime.fromisoformat(str(expire)))
            assert expire_dt < datetime.now(), "前置条件：截止时间应在过去"

        with allure.step("UI 篡改前端倒计时显示为 00:00 后提交"):
            page.set_timer_text("00:00")
            page.submit_exam()

        with allure.step("数据库断言：超时提交不应产生成绩"):
            record = DBUtil.query_one(
                "SELECT score, submit_time FROM exam_record ORDER BY id DESC LIMIT 1")
            allure.attach(
                str(record), name="BUG-003 数据库证据",
                attachment_type=allure.attachment_type.TEXT,
            )
            log.error("BUG-003 超时后数据库记录: %s", record)
            assert record["submit_time"] is None, f"[BUG-003] 超时后仍生成成绩: {record}"
