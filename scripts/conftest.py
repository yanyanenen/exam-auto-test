"""
pytest 全局夹具与钩子：
- driver：整个测试进程共享一个浏览器实例（只打开一次 Chrome，不再每个用例开关）
- api：接口客户端，供 UI + 接口混合断言
- pytest_runtest_makereport：失败用例自动截图并嵌入 Allure 报告

用例间数据隔离由各测试类的 setup_method/teardown_method 调用 reset_data 保证；
浏览器层面由 teacher_driver/student_driver 在每例开始时重新登录，互不污染。
"""
import sys
from pathlib import Path

import pytest
import allure

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
from utils import get_browser, close_browser, ApiClient, log, wait_until

# 整个 pytest 会话共享的浏览器，供失败截图钩子使用
_SHARED_DRIVER = None


def pytest_runtest_setup(item):
    """每条用例使用唯一 story（用例名），使 Allure Behaviors 按模块显示真实用例数。"""
    allure.dynamic.story(item.name)


@pytest.fixture(scope="session")
def driver(request):
    """整个测试会话只打开一次 Chrome，所有用例共用同一窗口，不再反复弹窗。"""
    global _SHARED_DRIVER
    browser = get_browser()
    _SHARED_DRIVER = browser
    browser.get(config.BASE_URL + "/index.html")
    yield browser
    close_browser(browser)
    _SHARED_DRIVER = None


@pytest.fixture(scope="function")
def api():
    """每个用例独立 API 客户端。"""
    return ApiClient()


@pytest.fixture(scope="function")
def teacher_driver(driver):
    """已通过 UI 登录教师账号的浏览器。"""
    from page import LoginPage
    login = LoginPage(driver)
    login.open()
    login.input_text("id", "username", config.ACCOUNTS["teacher"]["username"])
    login.input_text("id", "password", config.ACCOUNTS["teacher"]["password"])
    login.click("css selector", '[data-testid="login-btn"]')
    wait_until(lambda: "home.html" in driver.current_url or None, "教师 UI 登录跳转")
    assert "home.html" in driver.current_url, "教师 UI 登录失败"
    return driver


@pytest.fixture(scope="function")
def admin_driver(driver):
    """已通过 UI 登录管理员账号的浏览器。"""
    from page import LoginPage
    login = LoginPage(driver)
    login.open()
    login.input_text("id", "username", config.ACCOUNTS["admin"]["username"])
    login.input_text("id", "password", config.ACCOUNTS["admin"]["password"])
    login.click("css selector", '[data-testid="login-btn"]')
    wait_until(lambda: "home.html" in driver.current_url or None, "管理员 UI 登录跳转")
    assert "home.html" in driver.current_url, "管理员 UI 登录失败"
    return driver


@pytest.fixture(scope="function")
def student_driver(driver):
    """已通过 UI 登录学生账号的浏览器。"""
    from page import LoginPage
    login = LoginPage(driver)
    login.open()
    login.input_text("id", "username", config.ACCOUNTS["student"]["username"])
    login.input_text("id", "password", config.ACCOUNTS["student"]["password"])
    login.click("css selector", '[data-testid="login-btn"]')
    wait_until(lambda: "home.html" in driver.current_url or None, "学生 UI 登录跳转")
    assert "home.html" in driver.current_url, "学生 UI 登录失败"
    return driver


@pytest.fixture(scope="function")
def login_api(api):
    """已登录（教师）的 API 客户端。"""
    account = config.ACCOUNTS["teacher"]
    api.login(account["username"], account["password"])
    return api


@pytest.fixture(scope="function")
def student_api(api):
    """已登录（学生）的 API 客户端。"""
    account = config.ACCOUNTS["student"]
    api.login(account["username"], account["password"])
    return api


# ---------------------------------------------------------------------------
# 失败用例自动截图：hook 在用例失败时截取当前页面并 attach 到 Allure
# ---------------------------------------------------------------------------
@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, "rep_" + report.when, report)

    if report.when == "call" and report.failed:
        # session 级浏览器：从共享引用取；兼容旧的每用例 _exam_driver 属性
        browser = _SHARED_DRIVER or getattr(item, "_exam_driver", None)
        if browser is None:
            return
        try:
            from datetime import datetime
            name = f"FAIL_{item.name}_{datetime.now().strftime('%H%M%S')}"
            path = config.SCREENSHOT_DIR / f"{name}.png"
            browser.save_screenshot(str(path))
            allure.attach.file(
                str(path), name="失败截图", attachment_type=allure.attachment_type.PNG
            )
            # 同时把页面源码作为附件，便于定位前端报错
            allure.attach(
                browser.page_source, name="失败时页面源码",
                attachment_type=allure.attachment_type.HTML,
            )
            log.error("用例失败已截图: %s", path)
        except Exception as exc:  # noqa: BLE001
            log.error("失败截图异常: %s", exc)


def pytest_sessionfinish(session, exitstatus):
    """测试结束后写入 Allure 环境与分类元数据（--clean-alluredir 会清空，故每次重建）。"""
    import shutil
    results_dir = ROOT / "report" / "allure-results"
    results_dir.mkdir(parents=True, exist_ok=True)
    for filename in ("environment.properties", "categories.json"):
        src = ROOT / "config" / filename
        if src.exists():
            shutil.copyfile(src, results_dir / filename)
