"""
工具类：日志、浏览器管理、JSON 数据读取、弹窗处理、HTTP 接口客户端。
"""
import json
import logging
import os
import subprocess
import webbrowser
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Any, Dict

import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.alert import Alert

import config


# ---------------------------------------------------------------------------
# 日志：同时输出到控制台和文件，区分 info / error
# ---------------------------------------------------------------------------
def get_logger(name: str = "automation") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(getattr(logging, config.LOG_LEVEL))
    logger.propagate = False  # 避免 pytest 捕获日志时重复输出
    formatter = logging.Formatter(config.LOG_FORMAT)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    logger.addHandler(console)

    file_handler = TimedRotatingFileHandler(
        config.LOG_FILE, when="midnight", interval=1, backupCount=7,
        encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


log = get_logger()


def check(condition: bool, message: str, *, context: Any = None) -> bool:
    """断言并记录日志：成功写 DEBUG，失败写 ERROR 后抛出 AssertionError。

    用例中的关键断言统一走这里，便于在 log/automation.log 中按 ERROR 检索失败原因。
    """
    if context is not None:
        log.debug("断言上下文: %s", context)
    if condition:
        log.debug("断言通过: %s", message)
        return True
    log.error("断言失败: %s", message, exc_info=False)
    raise AssertionError(message)


# ---------------------------------------------------------------------------
# 浏览器管理
# ---------------------------------------------------------------------------
def _cached_chromedriver():
    """优先复用 Selenium Manager / webdriver-manager 已缓存的驱动，避免每次联网。"""
    roots = [
        Path.home() / ".cache" / "selenium" / "chromedriver",
        Path.home() / ".wdm" / "drivers" / "chromedriver",
    ]
    for root in roots:
        if not root.exists():
            continue
        candidates = [p for p in root.rglob("*")
                      if p.is_file() and p.name.lower() in ("chromedriver", "chromedriver.exe")]
        if candidates:
            return max(candidates, key=lambda p: p.stat().st_mtime)
    return None


def _find_chrome() -> str:
    """查找本机 Google Chrome 可执行文件（配置 > 常见安装路径 > 注册表）。"""
    configured = os.getenv("EXAM_CHROME_BIN")
    if configured and Path(configured).exists():
        return configured
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe"),
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    try:  # Windows 注册表兜底
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
        ) as key:
            value, _ = winreg.QueryValueEx(key, None)
            if Path(value).exists():
                return value
    except (ImportError, OSError):
        pass
    return ""


def open_in_browser(url: str) -> bool:
    """用 Google Chrome 打开 URL（演示自动跳转，失败回退默认浏览器且不中断测试）。"""
    chrome = _find_chrome()
    if chrome:
        try:
            subprocess.Popen([chrome, url])
            log.info("已用 Google Chrome 打开: %s", url)
            return True
        except OSError as exc:  # noqa: BLE001
            log.warning("Chrome 启动失败: %s，回退默认浏览器", exc)
    try:
        opened = webbrowser.open(url, new=2)
        log.info("未找到 Chrome，已用默认浏览器打开: %s (result=%s)", url, opened)
        return bool(opened)
    except Exception as exc:  # noqa: BLE001 - 浏览器不可用时不应阻断测试
        log.warning("浏览器打开失败: %s", exc)
        return False


def get_browser(headless: bool = None) -> webdriver.Chrome:
    """获取 Chrome 浏览器实例（有界面/无头模式可通过配置切换）。"""
    if headless is None:
        headless = config.HEADLESS
    options = Options()
    chrome_bin = os.getenv("EXAM_CHROME_BIN")
    if chrome_bin and Path(chrome_bin).exists():
        options.binary_location = chrome_bin
    if headless:
        options.add_argument("--headless=new")
    else:
        # 有界面演示：启动即最大化，日志与操作观众可见
        options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--remote-allow-origins=*")
    options.add_argument("--disable-gpu")
    options.add_argument(f"--window-size={config.WINDOW_WIDTH},{config.WINDOW_HEIGHT}")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})

    configured_path = Path(config.CHROMEDRIVER_PATH) if config.CHROMEDRIVER_PATH else None
    driver_path = configured_path if configured_path and configured_path.exists() else _cached_chromedriver()
    if driver_path:
        log.debug("使用已缓存/配置的 chromedriver: %s", driver_path)
        driver = webdriver.Chrome(service=Service(str(driver_path)), options=options)
    else:
        try:
            from webdriver_manager.chrome import ChromeDriverManager
            driver_path = ChromeDriverManager().install()
            log.info("webdriver-manager 已下载 ChromeDriver: %s", driver_path)
            driver = webdriver.Chrome(service=Service(driver_path), options=options)
        except Exception as exc:  # noqa: BLE001 - 离线时回退到 Selenium Manager
            log.warning("webdriver-manager 不可用，改用 Selenium Manager: %s", exc)
            driver = webdriver.Chrome(options=options)
    driver.implicitly_wait(config.IMPLICIT_WAIT)
    driver.set_page_load_timeout(30)
    log.info("浏览器已启动 (headless=%s)", headless)
    return driver


def close_browser(driver) -> None:
    """安全关闭浏览器。"""
    if driver is not None:
        try:
            driver.quit()
            log.info("浏览器已关闭")
        except Exception as exc:  # noqa: BLE001
            log.error("关闭浏览器失败: %s", exc)


# ---------------------------------------------------------------------------
# 测试数据
# ---------------------------------------------------------------------------
def read_json(filename: str) -> Any:
    """从 data 目录读取 JSON 测试数据。"""
    path = Path(filename)
    if not path.is_absolute():
        path = config.DATA_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    log.info("读取测试数据: %s", path.name)
    return data


def read_yaml(filename: str, key: str = None) -> Any:
    """从 data 目录读取 YAML 测试数据；传入 key 时返回该节点，便于取 cases 列表。"""
    import yaml

    path = Path(filename)
    if not path.is_absolute():
        path = config.DATA_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    log.info("读取测试数据: %s", path.name)
    return data[key] if key else data


# ---------------------------------------------------------------------------
# 弹窗处理
# ---------------------------------------------------------------------------
def get_alert_text(driver, accept: bool = True, timeout: int = None) -> str:
    """获取 JS 弹窗文本，默认接受弹窗。"""
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    timeout = timeout or config.EXPLICIT_WAIT
    try:
        WebDriverWait(driver, timeout).until(EC.alert_is_present())
        alert = Alert(driver)
        text = alert.text
        log.info("获取弹窗文本: %s", text)
        if accept:
            alert.accept()
        else:
            alert.dismiss()
        return text
    except Exception as exc:  # noqa: BLE001
        log.error("获取弹窗文本失败: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# 接口客户端（UI + 接口混合断言的核心）
# ---------------------------------------------------------------------------
def request_raw(method, endpoint, token=None, body=None, params=None, timeout=15):
    """直接发送 HTTP 请求并返回 (status_code, payload)，保留 401/403 等原始状态码。

    供权限矩阵、数据驱动等需要断言 HTTP 状态码的用例复用，避免各测试脚本重复拼装请求。
    """
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    kwargs = {"headers": headers, "timeout": timeout}
    if body is not None:
        kwargs["json"] = body
    if params is not None:
        kwargs["params"] = params
    url = f"{config.API_BASE_URL.rstrip('/')}/{endpoint.lstrip('/')}"
    log.debug("原始接口请求 %s %s body=%s params=%s", method, endpoint, body, params)
    resp = requests.request(method, url, **kwargs)
    try:
        payload = resp.json()
    except ValueError:
        payload = {"message": resp.text}
    log.info("原始接口 %s %s -> HTTP %s", method, endpoint, resp.status_code)
    return resp.status_code, payload


def login_token(role):
    """按配置账号登录获取 token；role 为 none 或不存在时返回 None。"""
    account = config.ACCOUNTS.get(role)
    if not account:
        return None
    _, payload = request_raw("POST", "/user/login", body={
        "username": account["username"], "password": account["password"],
    })
    return payload.get("data", {}).get("token")


class ApiClient:
    """轻量 HTTP 客户端：自动携带 token，统一解析 {code,message,data}。"""

    def __init__(self, base_url: str = None):
        self.base_url = (base_url or config.API_BASE_URL).rstrip("/")
        self.session = requests.Session()
        self.token = None
        self.user_info = {}

    def login(self, username: str, password: str) -> Dict:
        resp = self.session.post(
            f"{self.base_url}/user/login",
            json={"username": username, "password": password},
            timeout=15,
        )
        body = resp.json()
        if body.get("code") == 0:
            self.token = body["data"]["token"]
            self.user_info = body["data"]
            log.info("接口登录成功: %s (role=%s)", username, self.user_info.get("role"))
        else:
            log.error("接口登录失败: %s", body.get("message"))
        return body

    def request(self, method: str, path: str, **kwargs) -> Dict:
        url = f"{self.base_url}{path}"
        headers = kwargs.pop("headers", {})
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        headers.setdefault("Content-Type", "application/json")
        log.debug("接口请求 %s %s body=%s", method, path, kwargs.get("json"))
        try:
            resp = self.session.request(method, url, headers=headers, timeout=15, **kwargs)
        except requests.RequestException as exc:
            log.error("接口请求异常 %s %s: %s", method, path, exc)
            raise
        try:
            body = resp.json()
        except ValueError:
            body = {"code": -1, "message": resp.text, "data": {}}
        log.info("接口 %s %s -> HTTP %s, code=%s", method, path,
                 resp.status_code, body.get("code"))
        log.debug("接口响应 %s %s -> %s", method, path, body)
        if resp.status_code >= 400:
            log.error("接口返回异常状态 %s %s: HTTP %s, body=%s",
                      method, path, resp.status_code, body)
        elif body.get("code") not in (0, None):
            log.error("接口业务失败 %s %s: code=%s, message=%s",
                      method, path, body.get("code"), body.get("message"))
        return body

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def put(self, path, **kwargs):
        return self.request("PUT", path, **kwargs)

    def delete(self, path, **kwargs):
        return self.request("DELETE", path, **kwargs)

    def reset_data(self):
        """重置靶场数据，供 setup_method 用例隔离使用。"""
        log.debug("重置靶场测试数据")
        response = requests.post(f"{self.base_url}/test/reset", timeout=15)
        body = response.json()
        log.debug("重置数据结果: HTTP %s, %s", response.status_code, body)
        return body

    def snapshot(self):
        return self.get("/test/snapshot")
