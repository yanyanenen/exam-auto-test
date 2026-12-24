"""
【加分项】数据层校验：测试脚本直连 MySQL，验证 UI 操作后业务数据真实落库。
- 测试前：DBUtil 清理脏数据
- 测试中：UI 提交考试 → 接口断言 → 数据库断言（三重校验）
- 测试后：DBUtil 清理脏数据，保证用例隔离
"""
import allure
import pytest

from page import ExamPage, QuestionPage
from utils import ApiClient, DBUtil, check


@allure.feature("M5 成绩管理")
class TestDatabaseAssertion:
    STUDENT_ID = 2      # seed 学生 student01 的 user_id
    PAPER_ID = 1        # seed 已发布试卷

    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        with allure.step("测试前：DBUtil 清理上次遗留的脏数据"):
            DBUtil.clean_test_data()
        self.student_id = DBUtil.get_user_id("student01")
        check(self.student_id is not None, "前置条件：student01 应存在")

    def teardown_method(self):
        with allure.step("测试后：DBUtil 清理本次考试记录"):
            DBUtil.execute_sql("DELETE FROM exam_record WHERE user_id=%s", (self.student_id,))
        self.api.reset_data()

    @allure.title("TC_DB_001 UI提交考试后，数据库 exam_record 成绩正确落库")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_exam_score_written_to_database(self, student_driver):
        page = ExamPage(student_driver)

        with allure.step("UI：学生进入考试并全部答对后提交"):
            page.start_exam(self.PAPER_ID)
            for qid, opts in [(1, [0]), (2, [0, 1, 2]), (3, [0])]:
                for opt in opts:
                    page.answer_question(qid, opt)
            page.submit_exam()
            ui_score = page.get_final_score()

        # 第一重：UI 断言
        check(ui_score == 100, f"UI 显示分数错误: {ui_score}", context=ui_score)

        # 第二重：接口断言
        with allure.step("接口：查询我的成绩"):
            self.api.login("student01", "123456")
            api_score = self.api.get("/student/my_score")["data"][0]["score"]
            check(api_score == 100, f"接口成绩错误: {api_score}", context=api_score)

        # 第三重：数据库直连断言（核心加分点）
        with allure.step("数据库：DBUtil 直连 MySQL 查询 exam_record 表"):
            record = DBUtil.assert_exam_score(self.student_id, self.PAPER_ID, 100)
            allure.attach(
                str(record), name="exam_record 数据库记录",
                attachment_type=allure.attachment_type.TEXT,
            )
            check(record["submit_time"] is not None, "提交时间未落库", context=record)

    @allure.title("TC_DB_002 测试前造数据：DBUtil 插入试题后 UI 可见")
    @allure.severity(allure.severity_level.NORMAL)
    def test_db_seed_data_visible_in_ui(self, teacher_driver):
        title = "自动化测试_数据库造数据题"

        with allure.step("测试前造数据：DBUtil 直接向 question 表插入数据"):
            DBUtil.execute_sql(
                "INSERT INTO question(question_type,title,options,answer,analysis,difficulty) "
                "VALUES('single',%s,%s,%s,%s,'easy')",
                (title, '["A","B"]', '0', '造数据用例'),
            )
            DBUtil.assert_exists("question", "title=%s", (title,))

        with allure.step("UI：题库页面应能看到数据库插入的试题"):
            page = QuestionPage(teacher_driver)
            page.search(keyword=title)
            check(page.is_title_present(title), "UI 未显示数据库造的数据", context=title)

        with allure.step("测试后清理：DBUtil 删除造的数据"):
            DBUtil.execute_sql("DELETE FROM question WHERE title=%s", (title,))
            DBUtil.assert_exists("question", "title=%s", (title,), expected=False)

    @allure.title("TC_DB_003 UI删除未引用试题后，数据库真实删除")
    @allure.severity(allure.severity_level.NORMAL)
    def test_ui_delete_syncs_database(self, teacher_driver):
        """正面场景：删除未被试卷引用的试题，UI与数据库应一致。"""
        title = "自动化测试_待删除题"

        with allure.step("测试前造数据：DBUtil 插入一道未被引用的试题"):
            DBUtil.execute_sql(
                "INSERT INTO question(question_type,title,options,answer,analysis,difficulty) "
                "VALUES('single',%s,%s,%s,%s,'easy')",
                (title, '["A","B"]', '0', '删除同步用例'),
            )
            qid = DBUtil.get_question_id(title)
            check(qid is not None, "前置条件：待删除试题应已插入", context=title)

        with allure.step("UI：删除该试题"):
            page = QuestionPage(teacher_driver)
            page.delete_question(qid)

        with allure.step("数据库断言：试题已真实删除"):
            DBUtil.assert_exists("question", "id=%s", (qid,), expected=False, timeout=6)
            allure.attach(
                f"deleted question id={qid}",
                name="TC_DB_003 数据库证据", attachment_type=allure.attachment_type.TEXT,
            )
