"""在线考试作答：完整业务办理 + UI/接口混合断言 + 重复提交校验。"""
import allure

from page import ExamPage, ScorePage
from utils import ApiClient, DBUtil, check, log


@allure.feature("M4 在线考试作答")
class TestExam:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        log.info("--- setup: 重置考试数据 ---")

    def teardown_method(self):
        self.api.reset_data()
        log.info("--- teardown: 清理考试记录 ---")

    @allure.title("TC_EXAM_001 - 学生参加考试并提交获得满分")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_take_exam_full_score(self, student_driver):
        page = ExamPage(student_driver)

        with allure.step("UI 查看可参加考试列表"):
            papers = page.get_available_papers()
            check(len(papers) == 1, "应只有 1 套已发布试卷", context=len(papers))

        with allure.step("UI 进入考试并作答（全部正确答案）"):
            page.start_exam(1)
            # Q1 单选答案 0；Q2 多选答案 0,1,2；Q3 判断答案 0
            for qid, opts in [(1, [0]), (2, [0, 1, 2]), (3, [0])]:
                for opt in opts:
                    page.answer_question(qid, opt)

        with allure.step("UI 提交试卷并断言满分 100"):
            page.submit_exam()
            check(page.is_result_visible(), "提交后结果面板应可见")
            check(page.get_final_score() == 100, "UI 显示分数应为 100")

        # ---------- 接口双重断言 ----------
        with allure.step("接口 /api/student/my_score 校验成绩已入库"):
            self.api.login("student01", "123456")
            scores = self.api.get("/student/my_score")["data"]
            check(len(scores) == 1, "应返回 1 条成绩记录", context=scores)
            check(scores[0]["score"] == 100, "接口成绩应为 100", context=scores[0])
            check(scores[0]["paper_name"] == "Python 基础测试", "试卷名称不符")

        with allure.step("数据库断言：exam_record 中成绩与提交时间已落库"):
            student_id = DBUtil.get_user_id("student01")
            record = DBUtil.assert_exam_score(student_id, 1, 100)
            allure.attach(str(record), name="exam_record 数据库记录",
                          attachment_type=allure.attachment_type.TEXT)

        with allure.step("UI 成绩页断言显示相同分数"):
            score_page = ScorePage(student_driver)
            check(score_page.get_latest_score() == 100, "成绩页应显示 100")

    @allure.title("TC_EXAM_002 - 同一考试记录禁止重复提交")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_duplicate_submit(self):
        """接口层业务约束：同一 exam_record_id 只能提交一次。"""
        with allure.step("学生登录并进入考试获取 exam_record_id"):
            self.api.login("student01", "123456")
            start = self.api.get("/exam/start?paper_id=1")
            assert start["code"] == 0
            rid = start["data"]["exam_record_id"]

        with allure.step("第一次提交成功"):
            first = self.api.post("/exam/submit", json={
                "exam_record_id": rid, "answers": {"1": 0, "2": [0, 1, 2], "3": 0},
            })
            check(first["code"] == 0, "首次提交应成功", context=first)
            check(first["data"]["score"] == 100, "首次提交应得满分", context=first)

        with allure.step("数据库断言：首次提交的成绩已落库"):
            student_id = DBUtil.get_user_id("student01")
            DBUtil.assert_exam_score(student_id, 1, 100)

        with allure.step("第二次提交应被拒绝"):
            second = self.api.post("/exam/submit", json={
                "exam_record_id": rid, "answers": {"1": 0},
            })
            check(second["code"] != 0, "重复提交应被拒绝", context=second)
            check("请勿重复提交" in second["message"], "重复提交提示不符", context=second)
