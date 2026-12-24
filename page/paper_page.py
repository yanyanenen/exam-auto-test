"""试卷组卷管理页 Page Object。"""
import allure
from base import BasePage
from utils import wait_until
import config


class PaperPage(BasePage):
    def open(self):
        super().open(f"{config.BASE_URL}/papers.html")
        return self

    @allure.step("UI 新建试卷: {name}")
    def create_paper(self, name, duration, total_score, start, end):
        self.open()
        self.input_text(*self.testid("paper-name"), name)
        self.input_text(*self.testid("paper-duration"), duration)
        self.input_text(*self.testid("paper-total-score"), total_score)
        self.execute_script(
            "document.querySelector('[data-testid=paper-start]').value = arguments[0];"
            "document.querySelector('[data-testid=paper-start]').dispatchEvent(new Event('input',{bubbles:true}));",
            start,
        )
        self.execute_script(
            "document.querySelector('[data-testid=paper-end]').value = arguments[0];"
            "document.querySelector('[data-testid=paper-end]').dispatchEvent(new Event('input',{bubbles:true}));",
            end,
        )
        self.click(*self.testid("create-paper-btn"))
        return self

    def get_message(self):
        return self.wait_text(*self.testid("page-msg"))

    def get_paper_id_by_name(self, name):
        wait_until(lambda: name in self.driver.page_source or None, f"试卷 {name} 出现")
        for row in self.find_elements("css selector", '[data-testid^="paper-row-"]'):
            if name in row.text:
                return int(row.get_attribute("data-testid").split("-")[-1])
        return None

    @allure.step("UI 组卷: 试卷{paper_id} 添加试题{question_id}({score}分)")
    def add_question(self, paper_id, question_id, score):
        self.open()
        self.input_text(*self.testid("add-paper-id"), paper_id)
        self.input_text(*self.testid("add-question-id"), question_id)
        self.input_text(*self.testid("add-score"), score)
        self.click(*self.testid("add-question-to-paper-btn"))
        # 等待前端 async fetch(/exam_paper/add_question) 完成后再继续
        self.wait_text(*self.testid("page-msg"))

    @allure.step("UI 发布试卷: {paper_id}")
    def publish(self, paper_id):
        self.open()
        self.wait_visible(*self.testid(f"publish-{paper_id}"))
        self.click(*self.testid(f"publish-{paper_id}"))
        self.wait_text(*self.testid("page-msg"))  # 等待 /exam_paper/status 异步返回

    @allure.step("UI 下架试卷: {paper_id}")
    def offline(self, paper_id):
        self.open()
        self.click(*self.testid(f"offline-{paper_id}"))

    def get_score_sum(self, paper_id):
        def score():
            text = self.get_text(*self.testid(f"score-sum-{paper_id}")).strip()
            try:
                return int(text)
            except ValueError:
                return None

        return wait_until(score, f"试卷 {paper_id} 题目总分加载", timeout=6)

    def get_status(self, paper_id):
        return self.get_text(*self.testid(f"status-{paper_id}"))
