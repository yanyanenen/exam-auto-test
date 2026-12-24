"""登录模块：JSON 数据驱动 + UI/接口双重断言。"""
import allure
import pytest

import config
from page import LoginPage, HomePage
from utils import ApiClient, read_json, log

LOGIN_DATA = read_json("login_data.json")
ROLE_UI = {"teacher": "教师", "student": "学生", "admin": "管理员"}
IDS = [c["case_id"] for c in LOGIN_DATA]
PARAMS = [
    (c["case_id"], c["title"], c["username"], c["password"],
     c["expect_success"], c["expect_role"], c["expect_msg"])
    for c in LOGIN_DATA
]


@allure.feature("M1 用户与权限管理")
class TestLogin:
    """每个用例执行前后重置数据，保证用例隔离。"""

    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        log.info("--- setup: 重置测试数据 ---")

    def teardown_method(self):
        self.api.reset_data()
        log.info("--- teardown: 清理测试数据 ---")

    @allure.title("{case_id} - {title}")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.parametrize(
        "case_id,title,username,password,expect_success,expect_role,expect_msg",
        PARAMS, ids=IDS,
    )
    def test_login_ui_and_api(self, case_id, title, username, password,
                              expect_success, expect_role, expect_msg, driver):
        # ---------- 1. UI 操作 ----------
        login_page = LoginPage(driver)
        login_page.open()
        with allure.step(f"UI 输入账号 {username} 与密码并点击登录"):
            login_page.input_text("id", "username", username)
            login_page.input_text("id", "password", password)
            login_page.click("css selector", '[data-testid="login-btn"]')
            login_page.wait_login_result()

        # ---------- 2. UI 断言 ----------
        with allure.step("断言 UI 跳转与提示信息"):
            if expect_success:
                assert "home.html" in driver.current_url, "登录成功后应跳转到首页"
                home = HomePage(driver)
                assert home.get_current_role() == ROLE_UI.get(expect_role, expect_role), "角色显示不一致"
            else:
                msg = login_page.get_text("css selector", '[data-testid="login-msg"]')
                assert expect_msg in msg, f"错误提示不符: {msg}"

        # ---------- 3. 接口混合断言 ----------
        with allure.step("调用 /api/user/login 双重校验结果"):
            result = self.api.login(username, password)
            if expect_success:
                assert result["code"] == 0, f"接口应登录成功: {result}"
                assert result["data"]["role"] == expect_role
            else:
                assert result["code"] != 0
                assert expect_msg in result["message"]
