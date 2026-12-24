"""题库试题管理：新增试题 JSON 参数化 + UI/接口混合断言。"""
import allure
import pytest

from page import QuestionPage
from utils import ApiClient, DBUtil, check, read_json, log

DATA = read_json("question_data.json")
IDS = [c["case_id"] for c in DATA]
PARAMS = [
    (c["case_id"], c["title"], c["qtype"], c["qtitle"], c["options"],
     c["answer"], c["analysis"], c["difficulty"], c["expect_success"], c["expect_msg"])
    for c in DATA
]


@allure.feature("M2 题库试题管理")
class TestQuestionAdd:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        self.api.login("teacher01", "123456")
        log.info("--- setup: 重置题库数据 ---")

    def teardown_method(self):
        self.api.reset_data()
        log.info("--- teardown: 清理试题数据 ---")

    @allure.title("{case_id} - {title}")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.parametrize(
        "case_id,title,qtype,qtitle,options,answer,analysis,difficulty,expect_success,expect_msg",
        PARAMS, ids=IDS,
    )
    def test_add_question(self, case_id, title, qtype, qtitle, options, answer,
                          analysis, difficulty, expect_success, expect_msg, teacher_driver):
        page = QuestionPage(teacher_driver)
        with allure.step(f"UI 新增试题（题型={qtype}）"):
            page.add_question(qtype, qtitle, options, answer, analysis, difficulty)

        # ---------- UI 断言 ----------
        with allure.step("断言页面提示信息"):
            msg = page.get_message()
            if expect_success:
                check("新增成功" in msg, f"UI 未提示成功: {msg}", context=msg)
            else:
                check(expect_msg in msg, f"UI 错误提示不符: {msg}", context=msg)

        # ---------- 数据库断言 ----------
        with allure.step("数据库断言：试题落库状态与预期一致"):
            DBUtil.assert_exists(
                "question", "title=%s", (qtitle,),
                expected=expect_success, timeout=5 if expect_success else 0,
            )

        # ---------- 接口双重断言 ----------
        with allure.step("调用 /api/question/list 校验数据库真实存储"):
            result = self.api.get("/question/list", params={
                "page": 1, "page_size": 50, "keyword": qtitle,
            })
            assert result["code"] == 0
            matched = [q for q in result["data"]["list"] if q["title"] == qtitle]
            if expect_success:
                check(len(matched) == 1, f"接口未在数据库找到试题: {result}")
                q = matched[0]
                check(q["question_type"] == qtype, f"题型不符: {q}")
                check(q["analysis"] == analysis, f"解析不符: {q}")
                check(q["difficulty"] == difficulty, f"难度不符: {q}")
                # 单选用接口断言答案下标，多选为列表
                expect_answer = (int(answer) if qtype != "multiple"
                                 else [int(x) for x in answer.split(",")])
                check(q["answer"] == expect_answer, f"答案不符: {q}")
            else:
                check(len(matched) == 0, "非法试题不应写入数据库", context=result)

    @allure.title("TC_Q_LIST_001 - 试题列表分页与搜索")
    @allure.severity(allure.severity_level.NORMAL)
    def test_list_and_search(self, teacher_driver):
        page = QuestionPage(teacher_driver)
        with allure.step("UI 按题型筛选 + 关键字搜索"):
            page.search(qtype="single", keyword="Python")
        with allure.step("UI 断言列表存在数据"):
            assert page.get_row_count() > 0, "筛选后应有数据"
        with allure.step("接口断言返回条数与 UI 一致"):
            result = self.api.get("/question/list", params={
                "page": 1, "page_size": 50, "question_type": "single", "keyword": "Python",
            })
            assert result["code"] == 0
            assert result["data"]["total"] == page.get_row_count()
