"""试卷组卷管理：创建、组卷、发布、状态流转 + UI/接口混合断言。"""
import allure

from page import PaperPage
from utils import ApiClient, log, wait_until


@allure.feature("M3 试卷组卷管理")
class TestPaper:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        self.api.login("teacher01", "123456")
        self.paper_name = "自动化测试试卷_01"
        log.info("--- setup: 重置试卷数据 ---")

    def _find_paper(self, name):
        """显式等待接口返回精确匹配的试卷，避免异步落库竞态。"""
        def find():
            matches = [p for p in self.api.get(
                "/exam_paper/list", params={"keyword": name})["data"]["list"]
                if p["paper_name"] == name]
            return matches or None

        return wait_until(find, f"试卷 {name} 落库", timeout=6)

    def teardown_method(self):
        self.api.reset_data()
        log.info("--- teardown: 清理试卷数据 ---")

    @allure.title("TC_PAPER_001 - 新建试卷并组卷发布成功")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_create_and_publish(self, teacher_driver):
        page = PaperPage(teacher_driver)

        with allure.step("UI 新建试卷（总分 60）"):
            page.create_paper(self.paper_name, 60, 60,
                              "2026-01-01T00:00", "2027-12-31T23:59")
            assert "创建成功" in page.get_message()

        with allure.step("接口断言试卷已创建且状态为未发布"):
            papers = self._find_paper(self.paper_name)
            assert len(papers) == 1
            paper_id = papers[0]["id"]
            assert papers[0]["status"] == 0

        with allure.step("UI 组卷：添加 3 道题共 60 分"):
            for qid, score in [(1, 20), (2, 20), (3, 20)]:
                page.add_question(paper_id, qid, score)
                # 每次添加后等待接口确认真实落库，再添加下一题
                def question_added(qid=qid):
                    questions = self.api.get(
                        f"/exam_paper/detail?paper_id={paper_id}")["data"]["questions"]
                    return questions if any(q["id"] == qid for q in questions) else None

                wait_until(question_added, f"试题 {qid} 加入试卷 {paper_id}", timeout=6)
            # 用接口确认题目总分（DOM 渲染可能滞后，接口数据才是准的）
            d = self.api.get(f"/exam_paper/detail?paper_id={paper_id}")["data"]
            assert d["score_sum"] == 60, f"题目总分应为60，实际 {d['score_sum']}"

        with allure.step("等待组卷数据真实落库后再发布"):
            def paper_ready():
                detail = self.api.get(f"/exam_paper/detail?paper_id={paper_id}")["data"]
                return (detail if detail["score_sum"] == 60
                        and len(detail["questions"]) == 3 else None)

            wait_until(paper_ready, "组卷数据落库", timeout=6)

        with allure.step("UI 发布试卷"):
            page.publish(paper_id)

        # ---------- 接口双重断言 ----------
        with allure.step("接口断言试卷状态=已发布且题目分值正确"):
            detail = self.api.get(f"/exam_paper/detail?paper_id={paper_id}")["data"]
            assert detail["paper"]["status"] == 1, "发布后状态应为 1"
            assert detail["score_sum"] == 60
            assert len(detail["questions"]) == 3

    @allure.title("TC_PAPER_002 - 分值不一致时禁止发布")
    @allure.severity(allure.severity_level.NORMAL)
    def test_publish_score_mismatch(self, teacher_driver):
        page = PaperPage(teacher_driver)
        name = "自动化测试试卷_分值不一致"

        with allure.step("UI 新建试卷（总分 100）但只组 30 分题目"):
            page.create_paper(name, 60, 100,
                              "2026-01-01T00:00", "2027-12-31T23:59")
            matches = self._find_paper(name)
            assert len(matches) == 1, f"应精确匹配到 1 套试卷，实际 {matches}"
            pid = matches[0]["id"]
            page.add_question(pid, 1, 30)
            def score_ready():
                detail = self.api.get(f"/exam_paper/detail?paper_id={pid}")["data"]
                return detail if detail["score_sum"] == 30 else None

            wait_until(score_ready, f"试卷 {pid} 组卷 30 分落库", timeout=6)
            page.publish(pid)

        with allure.step("断言发布失败提示且接口状态仍未发布"):
            assert "题目总分与试卷总分不一致" in page.get_message()
            detail = self.api.get(f"/exam_paper/detail?paper_id={pid}")["data"]
            assert detail["paper"]["status"] == 0
