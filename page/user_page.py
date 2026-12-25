"""后台用户管理页 Page Object（M6）。"""
import config
from base import BasePage
from utils import wait_until


class UserPage(BasePage):
    def open(self):
        super().open(f"{config.BASE_URL}/users.html")
        return self

    def add_user(self, username, password, role="student", name="", phone=""):
        self.open()
        self.input_text(*self.testid("new-username"), username)
        self.input_text(*self.testid("new-password"), password)
        self.select_option(*self.testid("new-role"), role)
        self.input_text(*self.testid("new-name"), name)
        self.input_text(*self.testid("new-phone"), phone)
        self.click(*self.testid("add-user-btn"))

    def wait_message(self, contains=None):
        return self.wait_text(*self.testid("page-msg"), contains=contains)

    def get_message(self):
        return self.get_text(*self.testid("page-msg"))

    def get_rows(self, min_rows=1):
        self.open()

        def loaded():
            rows = self.find_elements("css selector", '[data-testid^="user-row-"]')
            return rows if len(rows) >= min_rows else None

        return wait_until(loaded, f"用户列表加载（至少 {min_rows} 行）", timeout=6)

    def is_username_present(self, username):
        for row in self.get_rows():
            cells = row.find_elements("css selector", "td")
            if len(cells) >= 2 and cells[1].text.strip() == username:
                return True
        return False

    def reset_password(self, user_id):
        self.click(*self.testid(f"reset-{user_id}"))
