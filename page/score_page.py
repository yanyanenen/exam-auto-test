"""考试成绩页 Page Object。"""
import allure
from base import BasePage
from utils import wait_until
import config


class ScorePage(BasePage):
    def open(self):
        super().open(f"{config.BASE_URL}/scores.html")
        return self

    def _wait_rows(self):
        def loaded():
            rows = self.find_elements("css selector", '[data-testid="score-row"]')
            if rows:
                return rows
            empty = self.find_elements("css selector", '[data-testid="empty"]')
            if empty and empty[0].is_displayed():
                return []
            return None

        return wait_until(loaded, "成绩列表加载", timeout=6)

    def get_rows(self):
        self.open()
        return self._wait_rows()

    @allure.step("UI 按试卷查询班级成绩: 试卷{paper_id}")
    def query_by_paper(self, paper_id):
        """教师视角：按试卷 ID 筛选班级成绩并等待列表渲染。"""
        self.open()
        self.input_text(*self.testid("filter-paper-id"), paper_id)
        self.click(*self.testid("search-btn"))
        return self._wait_rows()

    def get_latest_score(self):
        rows = self.get_rows()
        if not rows:
            return None
        return int(rows[0].find_element("css selector", '[data-testid="score-value"]').text)

    def is_empty(self):
        return self.is_exists(*self.testid("empty"))
