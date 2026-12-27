"""
基类 BasePage：对 Selenium 元素定位、输入、点击做二次封装，并接入 logging 与 Allure step。
所有页面对象继承本类。
"""
import sys
import time
import uuid
from pathlib import Path
import allure
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from utils import log, get_alert_text, wait_until


class BasePage:
    """页面对象基类。"""

    def __init__(self, driver):
        self.driver = driver
        self.timeout = config.EXPLICIT_WAIT

    @staticmethod
    def testid(name):
        """返回基于 data-testid 的定位元组，供页面对象复用。"""
        return "css selector", f'[data-testid="{name}"]'

    # ---------------------- 元素定位 ----------------------
    def _locator(self, by, value):
        """支持传入字符串 'id'/'xpath' 等，或 By.ID 常量。"""
        if isinstance(by, str):
            by = getattr(By, by.upper(), by)
        return by, value

    @allure.step("查找元素: {by}={value}")
    def find_element(self, by, value, timeout=None):
        locator = self._locator(by, value)
        try:
            el = WebDriverWait(self.driver, timeout or self.timeout, config.POLL_FREQ).until(
                EC.presence_of_element_located(locator)
            )
            log.info("定位成功: %s=%s", by, value)
            return el
        except TimeoutException:
            log.error("定位超时: %s=%s", by, value)
            raise

    @allure.step("等待元素可见: {by}={value}")
    def wait_visible(self, by, value, timeout=None):
        locator = self._locator(by, value)
        return WebDriverWait(self.driver, timeout or self.timeout, config.POLL_FREQ).until(
            EC.visibility_of_element_located(locator)
        )

    def find_elements(self, by, value):
        locator = self._locator(by, value)
        return self.driver.find_elements(*locator)

    def find_elements_when(self, by, value, min_count=1, timeout=None):
        """显式等待元素数量达标后返回，替代固定 sleep。"""
        locator = self._locator(by, value)
        wait_until(
            lambda: self.driver.find_elements(*locator)
            if len(self.driver.find_elements(*locator)) >= min_count else None,
            f"元素数量达到 {min_count}: {by}={value}",
            timeout=timeout or self.timeout,
        )
        return self.driver.find_elements(*locator)

    def wait_text(self, by, value, contains=None, timeout=None):
        """等待元素出现非空文本（或包含指定文本），返回文本。"""
        locator = self._locator(by, value)

        def ready():
            text = self.driver.find_element(*locator).text.strip()
            if contains is None:
                return text or None
            return text if contains in text else None

        text = wait_until(ready, f"文本就绪: {by}={value}", timeout=timeout or self.timeout)
        log.debug("等待文本完成: %s=%s -> %s", by, value, text)
        return text

    def is_exists(self, by, value, timeout=2):
        try:
            self.find_element(by, value, timeout)
            return True
        except TimeoutException:
            return False

    # ---------------------- 输入 / 点击 ----------------------
    @allure.step("输入文本: {value} <- {text}")
    def input_text(self, by, value, text, clear=True):
        el = self.wait_visible(by, value)
        if clear:
            el.clear()
        el.send_keys(str(text))
        log.info("输入文本: %s=%s -> %s", by, value, text)

    @allure.step("点击元素: {by}={value}")
    def click(self, by, value):
        def attempt():
            el = self.wait_visible(by, value, timeout=2)
            # 无头 Linux Chrome 的原生坐标点击可能受设备缩放/布局影响命中相邻按钮，
            # 直接对元素派发 click 事件更稳定；有界面模式保留真实鼠标点击
            if config.HEADLESS:
                try:
                    self.driver.execute_script("arguments[0].click();", el)
                except StaleElementReferenceException:
                    return None
                return True
            try:
                el.click()
            except StaleElementReferenceException:
                return None  # 列表刷新导致元素失效，重新定位
            except Exception:  # noqa: BLE001 - 被遮挡时用 JS 点击兜底
                try:
                    self.driver.execute_script("arguments[0].click();", el)
                except StaleElementReferenceException:
                    return None
            return True

        wait_until(attempt, f"点击 {by}={value}", timeout=self.timeout)
        log.info("点击成功: %s=%s", by, value)

    @allure.step("获取文本: {by}={value}")
    def get_text(self, by, value, timeout=None):
        text = self.find_element(by, value, timeout).text
        log.info("获取文本: %s=%s -> %s", by, value, text)
        return text

    @allure.step("下拉选择: {by}={value} -> {option}")
    def select_option(self, by, value, option):
        from selenium.webdriver.support.ui import Select
        el = self.find_element(by, value)
        Select(el).select_by_value(str(option))
        log.info("下拉选择: %s=%s -> %s", by, value, option)

    def wait_page_message(self, contains=None):
        """等待页面统一提示区 [data-testid="page-msg"] 出现文本。"""
        return self.wait_text(*self.testid("page-msg"), contains=contains)

    def get_page_message(self):
        """直接读取页面统一提示区文本。"""
        return self.get_text(*self.testid("page-msg"))

    def get_alert(self, accept=True):
        return get_alert_text(self.driver, accept=accept)

    # ---------------------- 页面操作 ----------------------
    def open(self, url):
        # 给旧文档打唯一导航令牌：Chrome 159 无头环境下 driver.get() 可能提前返回，
        # 仅凭 __exam_page_ready 会在旧文档上误判就绪，导致后续输入/点击落到即将被替换的页面。
        token = uuid.uuid4().hex
        try:
            self.driver.execute_script(
                "window.__exam_nav_token = arguments[0]; "
                "window.__exam_page_ready = false; "
                "try { sessionStorage.removeItem('exam_events'); } catch (e) {}",
                token,
            )
        except Exception:  # noqa: BLE001 - 首次打开 about:blank 时允许失败
            pass
        self.driver.get(url)
        def ready():
            return self.driver.execute_script(
                "return window.__exam_page_ready === true && "
                "window.__exam_nav_token !== arguments[0] && "
                "document.readyState === 'complete' && "
                "typeof window.api === 'function' && typeof window.showMsg === 'function'",
                token,
            )

        # 等待新文档（令牌不同）的 common.js 与内联提交监听执行完毕
        wait_until(
            lambda: True if ready() else None,
            f"页面脚本就绪: {url}",
            timeout=self.timeout,
        )
        # Chrome 159 无头环境对同一 URL 连续 get 时可能触发二次加载，
        # 通过 performance.timeOrigin 确认文档已稳定，避免输入落到即将被替换的页面
        for _ in range(3):
            origin = self.driver.execute_script("return performance.timeOrigin")
            time.sleep(0.15)
            if self.driver.execute_script("return performance.timeOrigin") == origin and ready():
                break
            wait_until(
                lambda: True if ready() else None,
                f"页面脚本重新就绪: {url}",
                timeout=self.timeout,
            )
        log.info("打开页面: %s", url)

    def refresh(self):
        self.driver.refresh()

    def execute_script(self, script, *args):
        return self.driver.execute_script(script, *args)

    @allure.step("保存截图: {name}")
    def screenshot(self, name):
        filename = f"{name}.png"
        path = config.SCREENSHOT_DIR / filename
        self.driver.save_screenshot(str(path))
        allure.attach.file(
            str(path), name=name, attachment_type=allure.attachment_type.PNG
        )
        log.info("截图保存: %s", path)
        return str(path)
