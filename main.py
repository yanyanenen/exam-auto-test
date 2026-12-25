"""
在线考试系统自动化测试 - 统一运行入口
=====================================
用法：
    python main.py               启动服务 + 执行测试 + 生成报告（默认等同 --all）
    python main.py --all         同默认流程，CI 推荐入口（自动拉起 MySQL 与靶场）
    python main.py --clean       清理旧报告/日志/截图/缓存
    python main.py --server      前台启动 FastAPI 靶场
    python main.py --test        自动拉起 MySQL 与靶场后仅执行 pytest
    python main.py --report      仅生成 Allure 报告
    python main.py --report-server   启动本地静态服务查看 Allure 报告（自动打开浏览器）
    python main.py --mode defect|fixed   切换缺陷/修复模式；可与其它参数组合

退出码：
    0 = 全部通过，或仅 3 个已知缺陷用例按预期失败（CI 视为成功）
    1 = 存在非预期失败
    2 = 服务/配置/环境异常
"""
import argparse
import functools
import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
PY = sys.executable

import config  # noqa: E402 - 需先切到项目根目录再导入配置

# 缺陷模式下这 3 条用例应当失败，失败即复现成功；修复模式由 FIX-* 用例验证
EXPECTED_DEFECT_CASES = {
    "test_bug_001_published_paper_editable",
    "test_bug_002_referenced_question_deletable",
    "test_bug_003_expired_exam_submit_allowed",
}
JUNIT_FILE = ROOT / "report" / "pytest-results.xml"


def run(cmd, check=True):
    """执行命令并透传输出。"""
    print(f"\n$ {' '.join(str(c) for c in cmd)}")
    return subprocess.run(cmd, cwd=ROOT, check=check)


def clean_artifacts():
    """清理旧报告、日志、截图和 pytest 缓存，保证每轮构建证据干净。"""
    print("[main] 清理旧报告/日志/截图...")
    for directory in (
        ROOT / "report" / "allure-results",
        ROOT / "report" / "allure-report",
        ROOT / ".pytest_cache",
    ):
        if directory.exists():
            try:
                shutil.rmtree(directory)
            except OSError as exc:
                print(f"[main] 警告：无法删除目录 {directory}: {exc}")
    for pattern in ("log/*.log", "screenshot/*.png", "report/*.xml"):
        for path in ROOT.glob(pattern):
            if path.is_file():
                try:
                    path.unlink()
                except OSError as exc:
                    # 某些环境（如 IDE 沙箱/文件被占用）禁止删除，不应阻断测试
                    print(f"[main] 警告：无法删除文件 {path}: {exc}")
    for directory in ("log", "screenshot", "report"):
        (ROOT / directory).mkdir(parents=True, exist_ok=True)
    print("[main] 清理完成")
    return 0


def wait_port(port, host="127.0.0.1", timeout=30):
    """等待端口就绪。"""
    import socket
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def _server_host_port():
    """从 config.BASE_URL 解析靶场地址，保证配置驱动一致。"""
    parsed = urlparse(config.BASE_URL)
    return parsed.hostname or "127.0.0.1", parsed.port or 8000


def start_mysql():
    """若 config.MYSQL_PORT 未监听，则启动项目专用 MySQL；返回 0 可用，2 失败。"""
    host, port = config.MYSQL_HOST, config.MYSQL_PORT
    if wait_port(port, host):
        print(f"[main] MySQL 已在 {host}:{port} 运行，跳过启动")
        return 0
    mysqld = Path(os.getenv("EXAM_MYSQL_BIN", r"D:\MySQL\bin")) / "mysqld.exe"
    defaults = os.getenv("EXAM_MYSQL_DEFAULTS", r"Z:\my.ini")
    if not mysqld.exists() or not Path(defaults).exists():
        print(f"[main] MySQL 未运行且无法自动启动（mysqld={mysqld}, defaults={defaults}）。"
              "请先按 README 启动 MySQL，或用 EXAM_MYSQL_BIN / EXAM_MYSQL_DEFAULTS 指定路径。",
              file=sys.stderr)
        return 2
    print(f"[main] 启动 MySQL ({host}:{port})...")
    (ROOT / "log").mkdir(parents=True, exist_ok=True)
    with open(ROOT / "log" / "server_console.log", "a", encoding="utf-8") as log:
        subprocess.Popen(
            [str(mysqld), f"--defaults-file={defaults}"], cwd=ROOT,
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
    if not wait_port(port, host, timeout=30):
        print("[main] MySQL 启动失败，请查看 log/server_console.log", file=sys.stderr)
        return 2
    print(f"[main] MySQL 就绪: {host}:{port}/{config.MYSQL_DATABASE}")
    return 0


def start_server():
    """后台启动靶场服务；返回 0 表示可用，2 表示启动失败。"""
    host, port = _server_host_port()
    if wait_port(port, host):
        print(f"[main] 靶场已在 {host}:{port} 运行，跳过启动")
        return 0
    print("[main] 启动 FastAPI 靶场...")
    (ROOT / "log").mkdir(parents=True, exist_ok=True)
    with open(ROOT / "log" / "server_console.log", "a", encoding="utf-8") as log:
        subprocess.Popen(
            [PY, "exam_system/run_server.py"], cwd=ROOT,
            stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
    if not wait_port(port, host, timeout=30):
        print("[main] 靶场启动失败，请查看 log/server_console.log", file=sys.stderr)
        return 2
    print(f"[main] 靶场就绪: http://{host}:{port}/docs")
    return 0


def _parse_test_results():
    """从 JUnit XML 中区分预期缺陷失败与真实失败。"""
    if not JUNIT_FILE.exists():
        return set(), set()
    failures, errors = set(), set()
    root = ET.parse(JUNIT_FILE).getroot()
    for case in root.iter("testcase"):
        for child in case:
            if child.tag == "failure":
                failures.add(case.get("name", ""))
            elif child.tag == "error":
                errors.add(case.get("name", ""))
    return failures, errors


def run_tests():
    """执行 pytest；仅预期缺陷失败时返回 0。"""
    print("[main] 执行测试...")
    JUNIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    proc = run([PY, "-m", "pytest", "-q", f"--junitxml={JUNIT_FILE}"], check=False)
    if proc.returncode == 0:
        print("[main] 测试全部通过")
        return 0

    failures, errors = _parse_test_results()
    unexpected = failures - EXPECTED_DEFECT_CASES
    expected = failures & EXPECTED_DEFECT_CASES
    if expected:
        print(f"[main] 已复现 {len(expected)} 个预期缺陷: {sorted(expected)}")
    if errors or unexpected:
        print(f"[main] 存在非预期失败: errors={sorted(errors)}, failures={sorted(unexpected)}",
              file=sys.stderr)
        return 1
    print("[main] 仅预期缺陷用例失败，CI 按成功处理")
    return 0


def keep_history():
    """把上一轮报告的 history 存入独立备份，再拷回新一轮结果目录，供 Trend 趋势图使用。
    备份目录 report/allure-history 不受 clean_artifacts 清理，保证多轮累积。"""
    backup = ROOT / "report" / "allure-history"
    report_history = ROOT / "report" / "allure-report" / "history"
    dst = ROOT / "report" / "allure-results" / "history"
    # 先保存本轮报告里 Allure 生成的历史（含本轮结果）
    if report_history.exists():
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(report_history, backup)
    # 再把备份拷回结果目录，供本轮 generate 读取
    if backup.exists():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(backup, dst)
        print("[main] 已保留历史数据，报告将显示 Trend 趋势")
    else:
        print("[main] 暂无历史数据，本轮为 Trend 首条记录")


def save_history_backup():
    """报告生成后，把 allure-report/history（含本轮结果）持久化到备份目录。"""
    src = ROOT / "report" / "allure-report" / "history"
    backup = ROOT / "report" / "allure-history"
    if src.exists():
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(src, backup)


def prepare_allure_metadata():
    """写入 Allure Environment 与 Categories 元数据，避免报告显示为空。"""
    results = ROOT / "report" / "allure-results"
    results.mkdir(parents=True, exist_ok=True)
    env_lines = [
        f"OS={os.name} ({sys.platform})",
        f"Python={sys.version.split()[0]}",
        "Framework=Selenium 4.52 + pytest 9.2 + allure-pytest 2.16",
        "Browser=Google Chrome (webdriver-manager 自动匹配)",
        "Database=MySQL 8.0.46 (exam_db)",
        "Execute=python main.py --all",
        "Mode=defect_mode (BUG-001/002/003 按设计复现)",
    ]
    (results / "environment.properties").write_text(
        "\n".join(env_lines) + "\n", encoding="utf-8")
    categories = [
        {"name": "预期缺陷复现（缺陷模式）",
         "matchedStatuses": ["failed"],
         "messageRegex": ".*BUG-00[123].*"},
        {"name": "产品缺陷", "matchedStatuses": ["failed"]},
        {"name": "测试脚本错误", "matchedStatuses": ["broken"]},
        {"name": "跳过用例", "matchedStatuses": ["skipped"]},
    ]
    (results / "categories.json").write_text(
        json.dumps(categories, ensure_ascii=False, indent=2), encoding="utf-8")


def generate_report():
    """生成 Allure HTML 报告；跨平台逐级回退，返回 0 成功，1 失败。"""
    print("[main] 生成 Allure 报告...")
    keep_history()
    prepare_allure_metadata()
    results = "report/allure-results"
    output = "report/allure-report"
    local_bin = ROOT / "tools" / "allure-2.34.1" / "bin"
    env = os.environ.copy()
    env["PATH"] = str(local_bin) + os.pathsep + env.get("PATH", "")

    # PyCharm / 普通终端不一定能找到 bash，因此 Windows 原生 bat 放在 shell 脚本之前
    candidates = []
    system_allure = shutil.which("allure")
    if system_allure:
        candidates.append(([system_allure, "generate", results, "-o", output, "--clean"], None))
    if (local_bin / "allure.bat").exists():
        candidates.append(([str(local_bin / "allure.bat"), "generate", results,
                            "-o", output, "--clean"], env))
    if (local_bin / "allure").exists():
        candidates.append(([str(local_bin / "allure"), "generate", results,
                            "-o", output, "--clean"], env))
    script = ROOT / "tools" / "run_allure.sh"
    if script.exists():
        candidates.append((["bash", str(script)], None))

    if not candidates:
        print("[main] 未找到 Allure CLI，跳过本地报告生成（可使用 CI 插件生成）")
        return 0

    last_error = None
    for cmd, run_env in candidates:
        try:
            proc = subprocess.run(cmd, cwd=ROOT, env=run_env, check=False)
        except (FileNotFoundError, OSError) as exc:
            last_error = exc
            print(f"[main] 报告命令不可用，尝试下一个: {cmd[0]} ({exc})")
            continue
        if proc.returncode == 0:
            save_history_backup()
            print(f"[main] 报告: {ROOT / 'report' / 'allure-report' / 'index.html'}")
            return 0
        last_error = f"{cmd[0]} 返回 {proc.returncode}"
        print(f"[main] 报告命令失败，尝试下一个: {last_error}")

    if last_error:
        print(f"[main] Allure 报告生成失败: {last_error}", file=sys.stderr)
    return 1


def serve_report():
    """用本地静态服务打开 report/allure-report，避免 allure open 路径错误导致 404。"""
    import http.server
    import socketserver

    report_dir = ROOT / "report" / "allure-report"
    if not (report_dir / "index.html").exists():
        print("[main] 未找到 Allure 报告，请先执行 python main.py --report", file=sys.stderr)
        return 2
    port = int(os.getenv("EXAM_REPORT_PORT", "8766"))
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(report_dir))
    socketserver.TCPServer.allow_reuse_address = True
    url = f"http://127.0.0.1:{port}/index.html"
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"[main] Allure 报告已启动: {url}（按 Ctrl+C 停止）")
        if not config.HEADLESS:
            from utils import open_in_browser
            open_in_browser(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


def open_demo_page(target):
    """有界面演示模式：自动用默认浏览器打开系统首页或 Allure 报告。

    CI（EXAM_HEADLESS=true）自动跳过，不影响持续集成。
    """
    if config.HEADLESS:
        return
    from utils import open_in_browser
    if target == "system":
        if config.AUTO_OPEN_SYSTEM:
            open_in_browser(config.BASE_URL + "/index.html")
    elif target == "report":
        if config.AUTO_OPEN_REPORT:
            index = ROOT / "report" / "allure-report" / "index.html"
            if index.exists():
                open_in_browser(index.as_uri())
            else:
                print(f"[main] 报告文件不存在，跳过自动打开: {index}")


def set_mode(mode):
    """切换缺陷/修复模式。defect=True，fixed=False。"""
    import requests

    rc = start_mysql() or start_server()
    if rc != 0:
        return rc
    value = (mode == "defect")
    try:
        resp = requests.put(
            f"{config.API_BASE_URL}/test/defect_mode",
            json={"defect_mode": value}, timeout=5,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"[main] 模式切换失败: {exc}", file=sys.stderr)
        return 2
    print(f"[main] 当前模式: {'缺陷模式' if value else '修复模式'}: {resp.json()}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="在线考试系统自动化测试运行入口")
    parser.add_argument("--server", action="store_true", help="前台启动靶场服务")
    parser.add_argument("--test", action="store_true", help="执行测试")
    parser.add_argument("--report", action="store_true", help="生成 Allure 报告")
    parser.add_argument("--report-server", action="store_true", help="启动本地静态服务查看 Allure 报告")
    parser.add_argument("--clean", action="store_true", help="清理旧报告/日志/截图")
    parser.add_argument("--all", action="store_true", help="清理+服务+测试+报告全流程")
    parser.add_argument("--mode", choices=["defect", "fixed"], help="运行时切换缺陷/修复模式")
    args = parser.parse_args()

    mode_only = args.mode and not (args.server or args.test or args.report
                                   or args.report_server or args.clean or args.all)
    if args.mode:
        rc = set_mode(args.mode)
        if mode_only:
            return rc
        if rc != 0:
            return rc

    if args.server:
        from exam_system.run_server import app
        import uvicorn
        host, port = _server_host_port()
        uvicorn.run(app, host=host, port=port)
        return 0

    if args.report_server:
        return serve_report()

    do_all = args.all or not (args.test or args.report or args.report_server or args.clean)
    if do_all:
        rc = clean_artifacts()
        if rc != 0:
            return rc
        rc = start_mysql() or start_server()
        if rc != 0:
            return rc
        open_demo_page("system")
        test_rc = run_tests()
        report_rc = generate_report()
        open_demo_page("report")
        print(f"[main] 完成。测试退出码={test_rc}，报告退出码={report_rc}")
        return test_rc or report_rc

    rc = 0
    if args.clean:
        rc = clean_artifacts() or rc
    if args.test:
        rc = start_mysql() or rc
        rc = start_server() or rc
        rc = run_tests() or rc
    if args.report:
        rc = generate_report() or rc
        open_demo_page("report")
    return rc


if __name__ == "__main__":
    sys.exit(main())
