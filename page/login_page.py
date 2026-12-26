"""登录页 Page Object。"""
import allure
from base import BasePage
from utils import log, wait_until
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
        """封装完整登录业务流程：打开页面 → 输入账号密码 → 点击登录 → 等待异步结果。

        CI 慢环境下偶发页面脚本与点击竞态，最多重试 3 次以保证稳定。
        """
        last_exc = TimeoutError("登录未成功")
        for attempt in range(3):
            self.open()
            values = None
            # 页面二次加载可能清空已输入内容，原地重填而不重新导航
            for refill in range(3):
                self.input_username(username)
                self.input_password(password)
                values = self.driver.execute_script(
                    "return [document.getElementById('username')?.value || '', "
                    "document.getElementById('password')?.value || '']"
                )
                if values == [username, password]:
                    break
                log.warning("登录输入未生效，重填 %d/3: %s", refill + 1, values)
            if values != [username, password]:
                last_exc = TimeoutError(f"登录输入未生效: {values}")
                continue
            # 清空旧提示，避免历史错误消息让 wait_login_result 提前返回
            self.driver.execute_script(
                "var m = document.getElementById('msg'); "
                "if (m) { m.textContent = ''; m.style.display = 'none'; }"
            )
            self.click(*self.testid("login-btn"))
            try:
                return self.wait_login_result(timeout=min(self.timeout, 12))
            except TimeoutError as exc:
                last_exc = exc
                log.warning("登录结果等待超时，第 %d 次重试: %s", attempt + 1, exc)
        raise last_exc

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

        try:
            wait_until(ready, "登录结果", timeout=timeout or self.timeout)
        except TimeoutError:
            state = self.driver.execute_script(
                "return {url: location.href, ready: document.readyState, "
                "flag: window.__exam_page_ready, hasApi: typeof window.api, "
                "user: document.getElementById('username')?.value, "
                "pwd: document.getElementById('password')?.value, "
                "msg: document.getElementById('msg')?.textContent, "
                "events: sessionStorage.getItem('exam_events'), "
                "token: localStorage.getItem('exam_token')}"
            )
            log.error("登录结果超时，页面状态: %s", state)
            raise
        return self
