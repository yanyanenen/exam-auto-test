"""
本地持续集成验证入口（与 .github/workflows/ci.yml 步骤完全一致）
================================================================
用法：
    python ci_local.py            执行 main.py --all → 统计 JUnit → 生成构建摘要与邮件内容
    python ci_local.py --summary  仅基于现有 report/pytest-results.xml 生成构建摘要与邮件内容

退出码：0 = 构建成功（仅 3 个预期缺陷失败）；1 = 存在非预期失败或执行异常
邮件发送：设置 MAIL_SERVER/MAIL_PORT/MAIL_USERNAME/MAIL_PASSWORD/MAIL_TO/MAIL_FROM 后自动 SMTP 发送；
未配置时仅生成 report/ci_email.html，不发送。
"""
import argparse
import os
import smtplib
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JUNIT = ROOT / "report" / "pytest-results.xml"
SUMMARY_FILE = ROOT / "report" / "ci_summary.txt"
EMAIL_FILE = ROOT / "report" / "ci_email.html"

EXPECTED_DEFECTS = {
    "test_bug_001_published_paper_editable",
    "test_bug_002_referenced_question_deletable",
    "test_bug_003_expired_exam_submit_allowed",
}


def collect_junit():
    total = passed = failed = skipped = expected_failed = 0
    unexpected = []
    if JUNIT.exists():
        for case in ET.parse(JUNIT).getroot().iter("testcase"):
            total += 1
            tags = {child.tag for child in case}
            if "skipped" in tags:
                skipped += 1
            elif "failure" in tags or "error" in tags:
                failed += 1
                if case.get("name", "") in EXPECTED_DEFECTS:
                    expected_failed += 1
                else:
                    unexpected.append(case.get("name", ""))
            else:
                passed += 1
    return {
        "total": total, "passed": passed, "failed": failed, "skipped": skipped,
        "expected_failed": expected_failed, "unexpected": unexpected,
    }


def build_summary(stats):
    return (f"用例总数={stats['total']}，通过={stats['passed']}，失败={stats['failed']}，"
            f"跳过={stats['skipped']}（预期缺陷复现={stats['expected_failed']}，"
            f"非预期失败={len(stats['unexpected'])}）")


def write_artifacts(stats, summary):
    SUMMARY_FILE.write_text(summary + "\n", encoding="utf-8")
    status = "成功" if not stats["unexpected"] else "失败"
    html_body = f"""<h3>在线题库模拟考试系统自动化测试 · 持续集成通知</h3>
<p>构建时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}　构建状态：<b>{status}</b></p>
<p>测试结果：<b>{summary}</b></p>
<p>Allure 报告：<code>report/allure-report/index.html</code>（python main.py --report-server）</p>
<p>说明：3 个 BUG 用例为<strong>预期失败</strong>，用于复现系统真实缺陷，详见附件《缺陷报告.md》。</p>"""
    if stats["unexpected"]:
        html_body += "<p>非预期失败用例：</p><ul>" + "".join(
            f"<li>{name}</li>" for name in stats["unexpected"]) + "</ul>"
    EMAIL_FILE.write_text(html_body, encoding="utf-8")
    return status


def send_email(subject, html_body):
    server = os.getenv("MAIL_SERVER")
    user = os.getenv("MAIL_USERNAME")
    if not server or not user:
        print("[ci_local] 未配置 MAIL_* 环境变量，跳过邮件发送，已生成 report/ci_email.html")
        return
    port = int(os.getenv("MAIL_PORT", "465"))
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = os.getenv("MAIL_FROM", user)
    msg["To"] = os.getenv("MAIL_TO", user)
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL(server, port, timeout=20) as smtp:
        smtp.login(user, os.getenv("MAIL_PASSWORD", ""))
        smtp.sendmail(user, msg["To"].split(","), msg.as_string())
    print("[ci_local] 邮件已发送")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", action="store_true", help="仅统计现有 JUnit 结果")
    args = ap.parse_args()

    if not args.summary:
        print("[ci_local] 步骤 1/3：执行 python main.py --all")
        rc = subprocess.call([sys.executable, "main.py", "--all"], cwd=ROOT)
        if rc != 0:
            print(f"[ci_local] 构建失败：main.py --all 返回 {rc}", file=sys.stderr)
            return 1

    print("[ci_local] 步骤 2/3：统计 JUnit 结果并生成邮件摘要")
    stats = collect_junit()
    summary = build_summary(stats)
    status = write_artifacts(stats, summary)
    print(f"[ci_local] {summary}")
    print(f"[ci_local] 构建状态：{status}")

    print("[ci_local] 步骤 3/3：邮件通知")
    send_email(f"【本地持续集成】构建{status} - 在线题库模拟考试系统", EMAIL_FILE.read_text(encoding="utf-8"))
    return 0 if not stats["unexpected"] else 1


if __name__ == "__main__":
    sys.exit(main())
