"""登录页 Page Object。"""
import allure
from base import BasePage
from utils import wait_until
import config


class LoginPage(BasePage):
    URL = config.LOGIN_URL

    def open(self):
        super().open(self.URL)
        return self

    def input_username(self, username):
        self.input_text(*self.testid("username"), username)
        return self

    def input_password(self, password):
        self.input_text(*self.testid("password"), password)
        return self

    @allure.step("UI 登录: {username}")
    def login(self, username, password):
        """封装完整登录业务流程：打开页面 → 输入账号密码 → 点击登录 → 等待异步结果。"""
        self.open()
        self.input_username(username)
        self.input_password(password)
        self.click(*self.testid("login-btn"))
        return self.wait_login_result()

    def get_error_message(self):
        return self.get_text(*self.testid("login-msg"))

    def is_login_success(self):
        return "home.html" in self.driver.current_url

    def wait_login_result(self, timeout=None):
        """等待登录异步结果：成功跳首页，失败显示错误提示。"""
        def ready():
            if "home.html" in self.driver.current_url:
                return True
            text = self.driver.find_element(*self.testid("login-msg")).text.strip()
            return text or None

        wait_until(ready, "登录结果", timeout=timeout or self.timeout)
        return self
