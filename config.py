"""全局配置：优先读 config.yaml，环境变量可覆盖，保留代码默认值兜底。"""
import os
from pathlib import Path

import yaml

# ---------------- 路径配置 ----------------
ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
LOG_DIR = ROOT_DIR / "log"
SCREENSHOT_DIR = ROOT_DIR / "screenshot"
REPORT_DIR = ROOT_DIR / "report"
ALLURE_RESULTS_DIR = REPORT_DIR / "allure-results"
ALLURE_REPORT_DIR = REPORT_DIR / "allure-report"

for _dir in (DATA_DIR, LOG_DIR, SCREENSHOT_DIR, REPORT_DIR, ALLURE_RESULTS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# ---------------- 读取 YAML 配置 ----------------
CONFIG_FILE = ROOT_DIR / "config.yaml"
DB_CONFIG_FILE = ROOT_DIR / "config" / "config.yaml"
with open(CONFIG_FILE, "r", encoding="utf-8") as _f:
    CFG = yaml.safe_load(_f) or {}
with open(DB_CONFIG_FILE, "r", encoding="utf-8") as _f:
    DB_CFG = yaml.safe_load(_f) or {}

_server = CFG.get("server", {})
_browser = CFG.get("browser", {})
# 数据库配置集中在 config/config.yaml；保留根 config.yaml 的 database 段作为兼容兜底
_db = DB_CFG.get("database", CFG.get("database", {}))
_log = CFG.get("logging", {})


def _env(key, yaml_value, default=None):
    """环境变量 > yaml 值 > 默认值。"""
    return os.getenv(key, yaml_value if yaml_value is not None else default)


# ---------------- 系统地址 ----------------
BASE_URL = _env("EXAM_BASE_URL", _server.get("base_url"), "http://127.0.0.1:8000")
API_BASE_URL = f"{BASE_URL}/api"
LOGIN_URL = BASE_URL + _server.get("login_path", "/index.html")
DOCS_URL = BASE_URL + _server.get("docs_path", "/docs")

# ---------------- 浏览器配置 ----------------
BROWSER = _env("EXAM_BROWSER", _browser.get("name"), "chrome")
CHROMEDRIVER_PATH = _env("EXAM_CHROMEDRIVER", _browser.get("driver_path"), "")
HEADLESS = str(_env("EXAM_HEADLESS", _browser.get("headless"), False)).lower() == "true"
# 演示模式：headless=false 时，运行流程自动在默认浏览器打开系统首页与 Allure 报告
_demo = CFG.get("demo", {})
AUTO_OPEN_SYSTEM = str(_env("EXAM_AUTO_OPEN_SYSTEM", _demo.get("auto_open_system", True))).lower() == "true"
AUTO_OPEN_REPORT = str(_env("EXAM_AUTO_OPEN_REPORT", _demo.get("auto_open_report", True))).lower() == "true"
DEMO_STAY_SECONDS = int(_env("EXAM_DEMO_STAY", _demo.get("stay_seconds", 30)))
WINDOW_WIDTH = int(_browser.get("window_width", 1440))
WINDOW_HEIGHT = int(_browser.get("window_height", 900))
IMPLICIT_WAIT = 0
EXPLICIT_WAIT = int(_env("EXAM_EXPLICIT_WAIT", _browser.get("explicit_wait", 10)))
POLL_FREQ = float(_browser.get("poll_freq", 0.1))

# ---------------- 数据库配置（供 db_util 与靶场共用） ----------------
MYSQL_HOST = _env("EXAM_MYSQL_HOST", _db.get("host"), "127.0.0.1")
MYSQL_PORT = int(_env("EXAM_MYSQL_PORT", _db.get("port"), 3307))
MYSQL_USER = _env("EXAM_MYSQL_USER", _db.get("user"), "root")
MYSQL_PASSWORD = _env("EXAM_MYSQL_PWD", _db.get("password"), "")
MYSQL_DATABASE = _env("EXAM_MYSQL_DB", _db.get("database"), "exam_db")
MYSQL_CHARSET = _db.get("charset", "utf8mb4")

# ---------------- 测试账号 ----------------
ACCOUNTS = CFG.get("accounts", {
    "teacher": {"username": "teacher01", "password": "123456", "role": "teacher"},
    "student": {"username": "student01", "password": "123456", "role": "student"},
    "admin": {"username": "admin01", "password": "123456", "role": "admin"},
})

# ---------------- 日志配置 ----------------
LOG_LEVEL = _log.get("level", "INFO")
LOG_FORMAT = _log.get(
    "format", "%(asctime)s [%(levelname)s] %(filename)s(%(funcName)s:%(lineno)d) - %(message)s")
LOG_FILE = LOG_DIR / "automation.log"

# ---------------- Allure 配置 ----------------
ALLURE_CLEAN_RESULTS = True

# ---------------- 缺陷模式 ----------------
# true：保留3个植入缺陷；false：启用全部业务约束（修复后行为）
DEFECT_MODE = str(_env("EXAM_DEFECT_MODE", CFG.get("defect_mode", True))).lower() == "true"
