#!/usr/bin/env bash
# 免安装生成 Allure 报告：自动定位 JDK 与项目内的 Allure CLI
# 用法（在 Git Bash 中）： bash tools/run_allure.sh [serve|generate]
set -e

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

MODE="${1:-generate}"

# 优先使用 PATH 中的 allure，其次使用项目内置 CLI
if command -v allure >/dev/null 2>&1; then
    ALLURE_BIN="$(command -v allure)"
elif [ -x "$PWD/tools/allure-2.34.1/bin/allure" ]; then
    ALLURE_BIN="$PWD/tools/allure-2.34.1/bin/allure"
else
    echo "未找到 Allure CLI，跳过本地报告生成（CI 可使用 Allure 插件）" >&2
    exit 0
fi

# Allure 依赖 Java；CI 通常由 setup-java 提供，本机优先用 IDEA 的 JDK
if [ -n "$JAVA_HOME" ] && [ -x "$JAVA_HOME/bin/java" ]; then
    export PATH="$JAVA_HOME/bin:$PATH"
elif [ -x "/d/Idea/JDK/bin/java" ]; then
    export JAVA_HOME="/d/Idea/JDK"
    export PATH="$JAVA_HOME/bin:$PATH"
elif [ -x "/d/Idea/IntelliJ IDEA 2025.2.5/jbr/bin/java" ]; then
    export JAVA_HOME="/d/Idea/IntelliJ IDEA 2025.2.5/jbr"
    export PATH="$JAVA_HOME/bin:$PATH"
fi

if ! command -v java >/dev/null 2>&1; then
    echo "未找到 Java，跳过本地报告生成" >&2
    exit 0
fi

if [ "$MODE" = "serve" ]; then
    "$ALLURE_BIN" serve report/allure-results
else
    "$ALLURE_BIN" generate report/allure-results -o report/allure-report --clean
    echo "报告已生成: report/allure-report/index.html"
fi
