"""显式等待封装：统一替代散落在用例和页面对象中的 time.sleep 轮询。"""
import time

from selenium.common.exceptions import (
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
)

import config
from .utils import log


RETRYABLE = (NoSuchElementException, StaleElementReferenceException, TimeoutException)


def wait_until(predicate, description, timeout=None, poll=None, raise_on_timeout=True):
    """轮询 predicate，返回第一个非 None 结果；超时可抛错或返回 False。

    predicate 返回 None 表示尚未就绪；返回 []、0 等其它值都视为有效结果。
    """
    timeout = config.EXPLICIT_WAIT if timeout is None else timeout
    poll = config.POLL_FREQ if poll is None else poll
    deadline = time.monotonic() + timeout
    while True:
        try:
            result = predicate()
            if result is not None:
                log.debug("等待达成: %s", description)
                return result
        except RETRYABLE as exc:  # 页面刷新时元素短暂失效属于正常竞态
            log.debug("等待中元素暂时不可用: %s (%s)", description, exc)
        if time.monotonic() >= deadline:
            if raise_on_timeout:
                log.error("等待超时: %s", description)
                raise TimeoutError(f"等待超时: {description}")
            log.warning("等待超时（非阻断）: %s", description)
            return False
        time.sleep(poll)
