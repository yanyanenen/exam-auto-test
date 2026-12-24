"""
单窗口演示模式：只打开一次 Google Chrome，按顺序演示被测系统全部功能。
==========================================================================
每个页面停留 config.DEMO_STAY_SECONDS 秒（默认 30 秒），全程在同一个浏览器
窗口内跳转，不再为每个步骤重复开关浏览器。适合答辩现场 6 分钟演示。

用法：
    python demo.py                       # 默认每个页面停留 30 秒
    EXAM_DEMO_STAY=5 python demo.py      # 临时改为 5 秒（快速自测）
    python demo.py --stay 10             # 命令行指定停留 10 秒
    python demo.py --keep-open           # 演示结束后保持浏览器打开

前提：MySQL(3307) 已启动、靶场服务可访问（脚本会自动启动/复用服务）。
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
import os
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import config
from utils import log, get_browser, close_browser, ApiClient
import main as runner


def stay(drv, title):
    """在当前页面停留指定秒数，并在日志/控制台提示演示进度。"""
    seconds = config.DEMO_STAY_SECONDS
    print(f"\n[演示] {title} —— 停留 {seconds} 秒（当前地址: {drv.current_url}）", flush=True)
    log.info("[演示] %s，停留 %s 秒", title, seconds)
    time.sleep(seconds)


def navigate(drv, url, title, locator=None):
    """在同一浏览器窗口内跳转页面，等待关键元素后出现再停留。"""
    drv.get(url)
    if locator:
        from utils import wait_until
        wait_until(lambda: drv.find_elements(*locator) or None, f"等待 {title} 加载")
    stay(drv, title)


def ensure_server():
    """确保靶场服务在 8000 端口可用，未启动则启动它。"""
    rc = runner.start_server()
    if rc != 0:
        print("[演示] 靶场服务启动失败，请检查 MySQL(3307) 是否已启动", file=sys.stderr)
        sys.exit(2)


def run_demo(keep_open=False):
    ensure_server()
    api = ApiClient()
    api.reset_data()  # 恢复干净的初始数据，保证演示可重复

    drv = get_browser(headless=False)  # 强制有界面，用同一个 Chrome 窗口
    print(f"\n[演示] 已打开 Google Chrome，共 {config.DEMO_STAY_SECONDS} 秒/页，全程单窗口\n", flush=True)

    try:
        # 1) 登录页：教师登录
        navigate(drv, config.BASE_URL + "/index.html", "① 登录页面",
                 ("css selector", '[data-testid="login-btn"]'))
        drv.find_element("id", "username").send_keys(config.ACCOUNTS["teacher"]["username"])
        drv.find_element("id", "password").send_keys(config.ACCOUNTS["teacher"]["password"])
        drv.find_element("css selector", '[data-testid="login-btn"]').click()
        from utils import wait_until
        wait_until(lambda: "home.html" in drv.current_url or None, "等待登录跳转首页")
        stay(drv, "② 登录成功，进入首页")

        # 2) 题库试题管理
        navigate(drv, config.BASE_URL + "/questions.html", "③ 题库试题管理",
                 ("css selector", '[data-testid="add-question-btn"]'))

        # 3) 试卷组卷管理
        navigate(drv, config.BASE_URL + "/papers.html", "④ 试卷组卷管理",
                 ("css selector", '[data-testid="create-paper-btn"]'))

        # 4) 退出教师，切换学生
        drv.get(config.BASE_URL + "/home.html")
        wait_until(lambda: drv.find_elements("css selector", '[data-testid="logout-btn"]') or None, "等待首页加载")
        drv.find_element("css selector", '[data-testid="logout-btn"]').click()
        wait_until(lambda: "index.html" in drv.current_url or None, "等待退出登录")
        stay(drv, "⑤ 退出登录，返回登录页")

        drv.find_element("id", "username").send_keys(config.ACCOUNTS["student"]["username"])
        drv.find_element("id", "password").send_keys(config.ACCOUNTS["student"]["password"])
        drv.find_element("css selector", '[data-testid="login-btn"]').click()
        wait_until(lambda: "home.html" in drv.current_url or None, "等待学生登录跳转")
        stay(drv, "⑥ 学生登录成功")

        # 5) 在线考试作答
        navigate(drv, config.BASE_URL + "/exam.html", "⑦ 在线考试作答",
                 ("css selector", '[data-testid="start-exam-1"]'))

        # 6) 成绩查询
        navigate(drv, config.BASE_URL + "/scores.html", "⑧ 考试成绩查询",
                 ("css selector", '[data-testid="score-title"]'))

        # 7) 回到首页收尾
        navigate(drv, config.BASE_URL + "/home.html", "⑨ 演示结束，回到首页",
                 ("css selector", '[data-testid="home-title"]'))

        print("\n[演示] 全部功能演示完成！", flush=True)
        log.info("[演示] 全部功能演示完成")
        if keep_open:
            print("[演示] 浏览器将保持打开（按 Ctrl+C 结束）", flush=True)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
        else:
            stay(drv, "⑩ 演示收尾，稍后关闭浏览器")
    finally:
        if not keep_open:
            close_browser(drv)


def main():
    parser = argparse.ArgumentParser(description="单窗口 Chrome 自动化测试演示")
    parser.add_argument("--stay", type=int, default=None, help="每页停留秒数（覆盖 config.yaml）")
    parser.add_argument("--keep-open", action="store_true", help="演示结束后保持浏览器打开")
    args = parser.parse_args()
    if args.stay is not None:
        config.DEMO_STAY_SECONDS = args.stay
    run_demo(keep_open=args.keep_open)


if __name__ == "__main__":
    main()
