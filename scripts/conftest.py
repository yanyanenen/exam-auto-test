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
from utils import get_browser, close_browser, ApiClient, log

# 整个 pytest 会话共享的浏览器，供失败截图钩子使用
_SHARED_DRIVER = None


def pytest_runtest_setup(item):
    """每条用例使用唯一 story（用例名），使 Allure Behaviors 按模块显示真实用例数。"""
    allure.dynamic.story(item.name)


def pytest_sessionstart(session):
    """执行前确保 MySQL 与靶场就绪；未启动时自动拉起，避免用例逐个报连接拒绝。"""
    if getattr(session.config.option, "collectonly", False):
        return
    import socket
    from urllib.parse import urlparse

    parsed = urlparse(config.BASE_URL)
    api_host = parsed.hostname or "127.0.0.1"
    api_port = parsed.port or 8000
    targets = (
        ("MySQL", config.MYSQL_HOST, config.MYSQL_PORT),
        ("FastAPI 靶场", api_host, api_port),
    )

    def alive(host, port):
        with socket.socket() as sock:
            sock.settimeout(0.5)
            return sock.connect_ex((host, port)) == 0

    missing = [f"{name} ({host}:{port})" for name, host, port in targets
               if not alive(host, port)]
    if not missing:
        return

    log.info("检测到依赖服务未启动: %s，自动拉起中...", "、".join(missing))
    import main  # 延迟导入运行入口，复用其 start_mysql / start_server
    if main.start_mysql() != 0 or main.start_server() != 0:
        pytest.exit(
            "自动拉起依赖服务失败: " + "、".join(missing)
            + "。请按 README 手动启动 MySQL 与 FastAPI 后重试。",
            returncode=2,
        )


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


def _ui_login(driver, role):
    """通过 LoginPage 的业务方法完成 UI 登录，夹具不直接操作原始定位符。"""
    from page import LoginPage
    account = config.ACCOUNTS[role]
    login = LoginPage(driver)
    login.login(account["username"], account["password"])
    assert login.is_login_success(), f"{role} UI 登录失败"
    return driver


@pytest.fixture(scope="function")
def teacher_driver(driver):
    """已通过 UI 登录教师账号的浏览器。"""
    return _ui_login(driver, "teacher")


@pytest.fixture(scope="function")
def admin_driver(driver):
    """已通过 UI 登录管理员账号的浏览器。"""
    return _ui_login(driver, "admin")


@pytest.fixture(scope="function")
def student_driver(driver):
    """已通过 UI 登录学生账号的浏览器。"""
    return _ui_login(driver, "student")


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
            # 附上最近日志片段，形成"截图 + 页面源码 + 日志"完整问题证据链
            log_file = config.LOG_FILE
            if log_file.exists():
                tail = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]
                allure.attach("\n".join(tail), name="失败时运行日志（最近60行）",
                              attachment_type=allure.attachment_type.TEXT)
            log.error("用例失败已截图: %s", path)
            try:
                browser_logs = browser.get_log("browser")
                if browser_logs:
                    log.error("浏览器控制台日志: %s", "\n".join(
                        str(x) for x in browser_logs[-20:]))
            except Exception as exc:  # noqa: BLE001
                log.warning("读取浏览器控制台日志失败: %s", exc)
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
