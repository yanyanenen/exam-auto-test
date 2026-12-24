"""题库试题管理页 Page Object。"""
import allure
from base import BasePage
from utils import get_alert_text, wait_until
import config


class QuestionPage(BasePage):
    def open(self):
        super().open(f"{config.BASE_URL}/questions.html")
        return self

    @allure.step("UI 新增试题: {title}")
    def add_question(self, qtype, title, options, answer, analysis, difficulty="medium"):
        self.open()
        self.select_option(*self.testid("qtype"), qtype)
        self.select_option(*self.testid("difficulty"), difficulty)
        self.input_text(*self.testid("qtitle"), title)
        self.input_text(*self.testid("qoptions"), "\n".join(options))
        self.input_text(*self.testid("qanswer"), answer)
        self.input_text(*self.testid("qanalysis"), analysis)
        self.click(*self.testid("add-question-btn"))
        return self

    def get_message(self):
        # 等待异步请求完成后提示文本被填充
        return self.wait_text(*self.testid("page-msg"))

    def search(self, qtype="", keyword=""):
        self.open()

        def list_ready():
            rows = self.find_elements("css selector", '[data-testid^="question-row-"]')
            empty = self.find_elements(*self.testid("empty-tip"))
            return rows or (empty if empty and empty[0].is_displayed() else None)

        wait_until(list_ready, "题库列表加载")
        self.select_option(*self.testid("filter-type"), qtype or "")
        self.input_text(*self.testid("filter-keyword"), keyword)
        self.click(*self.testid("search-btn"))
        wait_until(list_ready, "题库搜索结果渲染")

    def get_row_count(self):
        return len(self.find_elements("css selector", '[data-testid^="question-row-"]'))

    def is_title_present(self, title):
        return title in self.driver.page_source

    def get_question_id_by_title(self, title):
        """从列表行中解析出包含指定题干的试题 ID。"""
        for row in self.find_elements("css selector", '[data-testid^="question-row-"]'):
            if title in row.text:
                tid = row.get_attribute("data-testid")
                return int(tid.split("-")[-1])
        return None

    def delete_question(self, question_id):
        self.search()
        self.click(*self.testid(f"del-{question_id}"))
        # 删除按钮会触发 confirm 二次确认弹窗，需接受后才会真正删除
        alert_text = get_alert_text(self.driver, accept=True, timeout=5)
        return alert_text

    def get_empty_tip(self):
        return self.get_text(*self.testid("empty-tip"))
