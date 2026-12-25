"""
端到端业务流程测试（Selenium + PO）：覆盖跨模块真实业务链路。

- TC_FLOW_001：教师出题 → 组卷发布 → 学生考试 → 学生/教师成绩查询（UI + 接口 + 数据库三重断言）
- TC_FLOW_002：管理员新增学生 → 新学生登录 → 在线考试 → 成绩落库

用例全部通过 page/ 下页面对象的业务方法驱动浏览器，测试脚本不直接传递原始定位符；
跨角色切换均通过 LoginPage.login() 完成，体现真实用户操作流程。
"""
import allure
import pytest

import config
from page import (
    ExamPage, HomePage, LoginPage, PaperPage, QuestionPage, ScorePage, UserPage,
)
from utils import ApiClient, DBUtil, check, log, wait_until


@allure.feature("端到端业务流程（Selenium + PO）")
class TestBusinessFlow:
    """Selenium 驱动的多模块业务闭环，验证跨角色数据流转与真实落库。"""

    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        with allure.step("测试前：DBUtil 清理脏数据"):
            DBUtil.clean_test_data()
            DBUtil.execute_sql("DELETE FROM user WHERE username LIKE 'testui%'")

    def teardown_method(self):
        with allure.step("测试后：清理本次流程产生的数据"):
            DBUtil.execute_sql(
                "DELETE FROM exam_record WHERE user_id IN "
                "(SELECT id FROM user WHERE username LIKE 'testui%')")
            DBUtil.execute_sql("DELETE FROM user WHERE username LIKE 'testui%'")
            DBUtil.clean_test_data()
        self.api.reset_data()

    def _find_paper_id(self, name):
        """通过接口精确定位 UI 新建的试卷，避免仅凭页面文本猜测 ID。"""
        def find():
            papers = self.api.get(
                "/exam_paper/list", params={"keyword": name})["data"]["list"]
            matches = [p["id"] for p in papers if p["paper_name"] == name]
            return matches[0] if matches else None

        return wait_until(find, f"试卷 {name} 落库", timeout=6)

    @allure.title("TC_FLOW_001 - 教师出题→组卷发布→学生考试→成绩查询全链路")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_e2e_question_to_score(self, driver):
        q_title = "E2E流程题_Python断言"
        paper_name = "E2E流程试卷_满分100"
        home = HomePage(driver)

        with allure.step("1. 教师 UI 登录并确认角色"):
            LoginPage(driver).login(
                config.ACCOUNTS["teacher"]["username"],
                config.ACCOUNTS["teacher"]["password"],
            )
            check(home.get_current_role() == "教师", "教师首页角色显示错误")

        with allure.step("2. 教师 UI 新增单选题并校验落库"):
            question_page = QuestionPage(driver)
            question_page.add_question("single", q_title, ["A", "B"], "0", "E2E解析", "easy")
            check("新增成功" in question_page.get_message(), "新增试题应提示成功")
            qid = DBUtil.get_question_id(q_title)
            check(qid is not None, "新试题应写入数据库")
            allure.attach(f"question_id={qid}", name="新增试题ID",
                          attachment_type=allure.attachment_type.TEXT)

        with allure.step("3. 教师 UI 新建试卷、组卷并发布"):
            paper_page = PaperPage(driver)
            paper_page.create_paper(paper_name, 60, 100,
                                    "2026-01-01T00:00", "2027-12-31T23:59")
            check("创建成功" in paper_page.get_message(), "新建试卷应提示成功")
            pid = self._find_paper_id(paper_name)
            paper_page.add_question(pid, qid, 100)
            check("添加成功" in paper_page.get_message(), "组卷加题应提示成功")
            wait_until(
                lambda: self.api.get(f"/exam_paper/detail?paper_id={pid}")["data"]["score_sum"] == 100 or None,
                "组卷总分落库", timeout=6,
            )
            paper_page.publish(pid)
            check("状态更新成功" in paper_page.get_message(), "发布试卷应提示成功")
            detail = self.api.get(f"/exam_paper/detail?paper_id={pid}")["data"]
            check(detail["paper"]["status"] == 1 and detail["score_sum"] == 100,
                  "发布后试卷状态与题目总分不正确", context=detail)

        with allure.step("4. 学生 UI 登录并参加新发布试卷"):
            LoginPage(driver).login(
                config.ACCOUNTS["student"]["username"],
                config.ACCOUNTS["student"]["password"],
            )
            check(home.get_current_role() == "学生", "学生首页角色显示错误")
            exam_page = ExamPage(driver)
            papers = exam_page.get_available_papers()
            check(len(papers) == 2, f"应显示 2 套可参加试卷，实际 {len(papers)}")
            exam_page.start_exam(pid)
            exam_page.answer_question(qid, 0)
            exam_page.submit_exam()
            check(exam_page.get_final_score() == 100, "E2E 考试得分应为 100")

        with allure.step("5. 学生成绩页 / 接口 / 数据库三重断言"):
            score_page = ScorePage(driver)
            rows = score_page.get_rows()
            check(any("100" in row.text for row in rows), "学生成绩页应显示 100 分")
            self.api.login(config.ACCOUNTS["student"]["username"],
                           config.ACCOUNTS["student"]["password"])
            scores = self.api.get("/student/my_score")["data"]
            matched = [s for s in scores if s["paper_name"] == paper_name]
            check(len(matched) == 1 and matched[0]["score"] == 100,
                  "接口成绩与新试卷不符", context=scores)
            student_id = DBUtil.get_user_id(config.ACCOUNTS["student"]["username"])
            record = DBUtil.assert_exam_score(student_id, pid, 100)
            allure.attach(str(record), name="E2E 数据库成绩记录",
                          attachment_type=allure.attachment_type.TEXT)
            log.info("[TC_FLOW_001] 全链路成绩落库: %s", record)

        with allure.step("6. 教师 UI 登录查询班级成绩"):
            LoginPage(driver).login(
                config.ACCOUNTS["teacher"]["username"],
                config.ACCOUNTS["teacher"]["password"],
            )
            teacher_rows = ScorePage(driver).query_by_paper(pid)
            check(len(teacher_rows) == 1 and "student01" in teacher_rows[0].text
                  and "100" in teacher_rows[0].text,
                  "教师班级成绩页应显示学生 100 分",
                  context=[r.text for r in teacher_rows])
            self.api.login(config.ACCOUNTS["teacher"]["username"],
                           config.ACCOUNTS["teacher"]["password"])
            class_scores = self.api.get(f"/teacher/score_list?paper_id={pid}")["data"]
            check(len(class_scores) == 1 and class_scores[0]["score"] == 100,
                  "教师成绩接口数据不符", context=class_scores)

    @allure.title("TC_FLOW_002 - 管理员新增学生→新学生登录考试→成绩落库全链路")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_e2e_admin_create_student_exam(self, driver):
        new_user = "testuiflow001"
        home = HomePage(driver)

        with allure.step("1. 管理员 UI 登录并新增学生账号"):
            LoginPage(driver).login(
                config.ACCOUNTS["admin"]["username"],
                config.ACCOUNTS["admin"]["password"],
            )
            check(home.get_current_role() == "管理员", "管理员首页角色显示错误")
            user_page = UserPage(driver)
            user_page.add_user(new_user, "123456", "student", "流程学生", "13800001234")
            check("新增成功" in user_page.wait_message("新增成功"), "新增学生账号应提示成功")
            uid = DBUtil.get_user_id(new_user)
            check(uid is not None, "新学生账号应写入数据库")

        with allure.step("2. 新学生 UI 登录并确认身份"):
            LoginPage(driver).login(new_user, "123456")
            check(home.get_current_role() == "学生", "新账号应为学生角色")
            check(home.get_current_user() == new_user, "首页用户名应为新建账号")
            allure.attach(f"user_id={uid}, username={new_user}", name="新建学生账号",
                          attachment_type=allure.attachment_type.TEXT)

        with allure.step("3. 新学生 UI 完成默认试卷作答并提交"):
            exam_page = ExamPage(driver)
            exam_page.start_exam(1)
            for qid, opts in [(1, [0]), (2, [0, 1, 2]), (3, [0])]:
                for opt in opts:
                    exam_page.answer_question(qid, opt)
            exam_page.submit_exam()
            check(exam_page.get_final_score() == 100, "新学生考试得分应为 100")

        with allure.step("4. 成绩页与数据库一致性断言"):
            check(ScorePage(driver).get_latest_score() == 100, "成绩页应显示 100 分")
            record = DBUtil.assert_exam_score(uid, 1, 100)
            check(record["submit_time"] is not None, "提交时间未落库", context=record)
            allure.attach(str(record), name="新学生成绩数据库记录",
                          attachment_type=allure.attachment_type.TEXT)
