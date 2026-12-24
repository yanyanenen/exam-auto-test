"""考试成绩页 Page Object。"""
from base import BasePage
from utils import wait_until
import config


class ScorePage(BasePage):
    def open(self):
        super().open(f"{config.BASE_URL}/scores.html")
        return self

    def get_rows(self):
        self.open()

        def loaded():
            rows = self.find_elements("css selector", '[data-testid="score-row"]')
            if rows:
                return rows
            empty = self.find_elements("css selector", '[data-testid="empty"]')
            if empty and empty[0].is_displayed():
                return []
            return None

        return wait_until(loaded, "成绩列表加载", timeout=6)

    def get_latest_score(self):
        rows = self.get_rows()
        if not rows:
            return None
        return int(rows[0].find_element("css selector", '[data-testid="score-value"]').text)

    def is_empty(self):
        return self.is_exists(*self.testid("empty"))
