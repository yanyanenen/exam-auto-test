# 在线考试系统 · UI 自动化测试项目

基于 **Python + Selenium + pytest + Allure + requests + pymysql** 的自动化测试工程，面向“在线考试系统”六大模块（M1 用户与权限、M2 题库试题管理、M3 试卷组卷管理、M4 在线考试作答、M5 成绩管理、M6 后台用户管理），其中题库、组卷、考试为核心模块，覆盖基础必做项与 90+ 加分项，含 **UI + 接口 + 数据库三重断言**。

> 数据库分两层，请勿混淆：
> 1. **被测后端**（`exam_system/server.py`）连 MySQL `exam_db` 存试题/试卷/成绩，是业务必须；
> 2. **测试脚本**（`utils/db_util.py`）独立连同一个库，只做造数据、结果校验、清理脏数据，是冲高分的加分项。

## 课程设计文档索引

| 文档 | 说明 |
| --- | --- |
| [测试计划.md](测试计划.md) | 测试范围、环境、策略、进度、准入准出与风险分析 |
| [测试用例.md](测试用例.md) | 六模块共 114 条用例清单（六模块各 ≥15 条，含 2 条端到端业务流程）与等价类/边界值设计 |
| [测试报告.md](测试报告.md) | 执行结果、缺陷统计、质量评价、结论与建议 |
| [缺陷报告.md](缺陷报告.md) | 3 个真实缺陷的复现步骤、证据与修复回归闭环 |

---

## 一、快速开始

### 1. 环境准备

```bash
# 推荐：使用项目自带虚拟环境（Python 3.9+，依赖已锁定精确版本）
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac
pip install -r requirements.txt

# 或直接用系统 Python：
pip install -r requirements.txt

# 确认 Chrome 已安装。chromedriver 由 webdriver-manager 自动匹配下载；
# 也可在 config.yaml 配置 driver_path，或用环境变量 EXAM_CHROMEDRIVER 指定本地驱动。
```

### 工具清单对照（实训要求 vs 本项目）

| 实训工具要求 | 本项目状态 | 说明 |
| --- | --- | --- |
| IDEA + SpringBoot + Maven（Java 后端） | ✅ 等价替代：FastAPI + Python | 后端用 FastAPI 实现同等 REST API + JWT + MySQL，AI 生成/调试更省事，被测系统业务规则完全一致；理由见第八节复杂度论证 |
| VS Code / IDEA 前端 | ✅ 静态 HTML + data-testid | 8 个页面（含用户管理页），元素均带稳定 `data-testid`，便于 Selenium 定位 |
| MySQL + DBeaver | ✅ MySQL 8.0.46 | 数据库已接入；DBeaver 为可视化工具，按需自行安装 |
| PyCharm + Python | ✅ Python 3.14 + `.venv` | 依赖锁定精确版本，避免解析冲突 |
| pytest / selenium / allure-pytest / pymysql | ✅ 全部安装 | 已实测：`111 passed, 3 failed(预期缺陷)`，共 114 条 |
| **pyyaml + yaml 配置** | ✅ `config.yaml` + `config/config.yaml` | 账号/地址/浏览器在根配置，数据库配置独立到 `config/config.yaml`；环境变量可覆盖 |
| Allure CLI | ✅ 内置 2.34.1 + JDK | `bash tools/run_allure.sh` 一键生成，未安装时自动跳过由 CI 插件生成 |
| Chrome + ChromeDriver | ✅ 已用 | 默认有界面模式自动弹出 Chrome 窗口；系统首页与 Allure 报告自动用 Google Chrome 打开；CI 用 `EXAM_HEADLESS=true` 切无头 |
| **GitHub Actions（Git 持续集成）** | ✅ `.github/workflows/ci.yml` | Git push/PR/定时/手动触发，MySQL service + Chrome + Allure 归档 + SMTP 邮件发送测试结果 |
| Postman / Xmind / Snipaste | 外部工具 | 可选辅助，不影响代码交付 |

### 2. 启动 MySQL 与测试靶场（被测系统）

靶场业务数据存 MySQL。项目自带独立数据目录，用 `subst` 映射无空格路径后启动（避免 Windows 路径空格问题）：

```bash
# 一次性：映射 Z: 到本项目的 .mysql 目录
subst Z: "d:\2026web应用测试 MSN\exam_auto_test\.mysql"

# 启动专用 MySQL（端口 3307，root 空密码，独立于本机 MYSQL80 服务）
"D:/MySQL/bin/mysqld.exe" --defaults-file=Z:/my.ini

# 另开终端：启动 FastAPI 靶场（自动建库表/种子数据）
python exam_system/run_server.py
```

> 数据库连接参数可用环境变量覆盖：`EXAM_MYSQL_HOST/PORT/USER/PWD/DB`（默认 127.0.0.1 / 3307 / root / 空 / exam_db）。
>
> **一键自动拉起**：`python main.py --all`（或 `--test`）在 3307 端口未监听时会自动启动上述 MySQL，在 8000 端口未监听时自动启动 FastAPI；MySQL 路径不符时可用 `EXAM_MYSQL_BIN`（指向 `mysqld.exe` 所在目录）与 `EXAM_MYSQL_DEFAULTS`（指向 `my.ini`）覆盖。直接运行 `pytest` 时 `scripts/conftest.py` 也会先检查并自动拉起这两个依赖服务，不再出现上百条用例逐个报连接拒绝的情况。

启动后访问：

- 系统首页：<http://127.0.0.1:8000/index.html>
- Swagger 接口文档：<http://127.0.0.1:8000/docs>

测试账号：

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 教师 | teacher01 | 123456 |
| 学生 | student01 | 123456 |
| 管理员 | admin01 | 123456 |

### 3. 执行测试

**有界面演示模式（默认）**：`config.yaml` 中 `browser.headless: false`，运行测试时会自动弹出 Google Chrome 窗口并展示每一步操作；`main.py --all` 跑完后还会用 Chrome 自动打开系统首页（`http://127.0.0.1:8000/index.html`）与 Allure 报告（`report/allure-report/index.html`），适合答辩现场演示。需无头环境时执行 `set EXAM_HEADLESS=true`（Windows）或 `export EXAM_HEADLESS=true`（Linux/Mac）覆盖，CI 已默认设置。可用 `EXAM_CHROME_BIN` 指定 Chrome 可执行文件精确路径。

**单窗口演示（答辩用）**：只打开一次 Google Chrome，依次演示登录→题库→试卷→考试→成绩全部功能，每次跳转停留 30 秒（`config.yaml` 的 `demo.stay_seconds` 可改），全程同一窗口不再反复开关浏览器。

```bash
python demo.py                # 每个页面停留 30 秒
python demo.py --stay 10      # 临时改为停留 10 秒
python demo.py --keep-open    # 演示结束保持浏览器打开
```

**推荐统一入口（CI 使用同一命令）：**

```bash
python main.py --all          # 清理旧证据 → 启动/复用靶场 → 执行测试 → 生成 Allure 报告
python main.py --clean        # 只清理报告/日志/截图/缓存
python main.py --test         # 只执行 pytest
python main.py --report       # 只生成报告
python main.py --mode defect  # 切到缺陷模式（默认）
python main.py --mode fixed   # 切到修复模式
```

`main.py` 退出码：`0`=全部通过或仅 3 个已知缺陷按预期复现（CI 视为成功）；`1`=存在非预期失败；`2`=服务/环境异常。它通过 JUnit XML 白名单识别 `test_bug_001/002/003`，不会把预期复现误判为构建失败。

**直接用 pytest 分组执行：**

```bash
# 全部用例（含 3 个预期失败的缺陷验证用例）
pytest -q

# 只跑数据驱动用例（49 条，三模块 YAML 外置）
pytest scripts/test_data_driven.py -q

# 只跑功能用例（含数据库校验）
pytest scripts/test_login.py scripts/test_question.py scripts/test_paper.py scripts/test_exam.py scripts/test_db_assert.py -q

# 只跑数据层校验用例（加分项）
pytest scripts/test_db_assert.py -q

# 只跑 M6 后台用户管理用例（15 条）
pytest scripts/test_user_admin.py -q

# 只跑 Selenium 端到端业务流程用例（2 条）
pytest scripts/test_business_flow.py -q

# 只跑缺陷复现 / 修复验证
pytest -m defect -q
pytest scripts/test_fix_verification.py -q
```

**修复模式一键验证（0 失败）**：缺陷模式的 3 条 BUG 用例按设计应失败；想现场演示“缺陷已修复、全部通过”，切到修复模式并排除缺陷复现用例即可：

```bash
# 1. 切到修复模式（业务约束启用）
python main.py --mode fixed

# 2. 排除缺陷复现用例后执行，输出 111 passed, 0 failed
pytest -q --ignore=scripts/test_defects.py

# 3. 刷新 Allure 报告（0 失败口径）
export PATH="/d/Idea/JDK/bin:$PWD/tools/allure-2.34.1/bin:$PATH"
allure generate report/allure-results -o report/allure-report --clean
```

> 说明：`test_fix_verification.py` 会自动切到修复模式验证 FIX-001/002/003 并在 teardown 恢复；修复模式全量验证时排除 `test_defects.py`，是因为那 3 条用例专门断言“缺陷仍然存在”，修复后它们理应不再失败。演示完用 `python main.py --mode defect` 切回缺陷模式。

### 4. 生成 Allure 报告

本项目已内置免安装方案：JDK 使用本机的 `D:/Idea/JDK`（IDEA 关联的那套），Allure CLI 放在 `tools/allure-2.34.1`，无需全局安装。

**推荐（不依赖系统 Allure / JDK，自动打开浏览器）：**

```bash
python main.py --report            # 由 report/allure-results 生成静态报告到 report/allure-report
python main.py --report-server     # 启动本地静态服务并打开 http://127.0.0.1:8766/index.html
```

> 端口可用 `EXAM_REPORT_PORT` 覆盖；`--all` 已包含生成报告。静态报告入口为 `report/allure-report/index.html`，**注意不要执行 `allure open report`**——`report/` 目录本身没有 `index.html`，会返回 404；应使用 `allure open report/allure-report`。

使用已安装的 Allure CLI 时：

```bash
# Git Bash：先把 JDK 与 Allure 加入 PATH（注意 Git Bash 用 /d/ 这种路径）
export PATH="/d/Idea/JDK/bin:$PWD/tools/allure-2.34.1/bin:$PATH"

# 启动临时报告服务（浏览器自动打开）
allure serve report/allure-results

# 或生成静态站点并打开（路径必须是 report/allure-report，不是 report）
allure generate report/allure-results -o report/allure-report --clean
allure open report/allure-report
```

PowerShell 中等价写法：

```powershell
$env:PATH = "D:\Idea\JDK\bin;$PWD\tools\allure-2.34.1\bin;$env:PATH"
.\tools\allure-2.34.1\bin\allure.bat generate report\allure-results -o report\allure-report --clean
.\tools\allure-2.34.1\bin\allure.bat open report\allure-report
```

> 说明：IDEA 的 Project SDK 只服务于 IDE 内部编译；命令行 `allure` 依赖系统的 `java`，因此必须把 JDK 的 `bin` 加入 PATH。已将 JDK 路径写进 `tools/` 下的启动脚本，见 `tools/run_allure.sh`。

### 5. 预期结果

- 全量：`114 collected → 111 passed, 3 failed`
- 3 failed 固定为 `test_bug_001/002/003`，即成功复现 3 个真实缺陷；`main.py --all` 返回 0
- 其中数据驱动用例 49 条（题库 18 / 考试 16 / 成绩 15）全部通过
- M6 后台用户管理 15 条（`scripts/test_user_admin.py`）与端到端业务流程 2 条（`scripts/test_business_flow.py`）全部通过
- 修复验证 `test_fix_verification.py`：3 passed
- 失败截图自动保存到 `screenshot/`，连同页面源码与最近 60 行运行日志嵌入 Allure 报告

---

## 二、目录结构

```
exam_auto_test/
├── base/                 # 基类：二次封装定位/输入/点击 + 日志 + Allure step
│   └── base_page.py
├── page/                 # PO 页面对象层（7 个页面对象）
│   ├── login_page.py / home_page.py / question_page.py
│   ├── paper_page.py / exam_page.py / score_page.py
│   └── user_page.py             # 后台用户管理页
├── scripts/              # 测试用例与 pytest 夹具
│   ├── conftest.py              # driver/api 夹具 + 失败自动截图钩子
│   ├── test_login.py            # 登录 JSON 参数化 + UI/接口双断言
│   ├── test_question.py         # 新增试题参数化 + UI/接口双断言
│   ├── test_paper.py            # 组卷发布 + 状态流转
│   ├── test_exam.py             # 完整考试流程 + 重复提交校验
│   ├── test_db_assert.py        # UI+接口+数据库三重断言
│   ├── test_config_driven.py    # YAML 配置驱动用例
│   ├── test_defects.py          # 3 个缺陷复现用例（预期失败）
│   ├── test_fix_verification.py # 3 个修复验证用例
│   ├── test_data_driven.py      # ✨ 49 条 YAML 数据驱动用例运行器
│   ├── test_user_admin.py       # M6 后台用户管理 15 条用例
│   ├── test_auth_api.py         # M1 权限接口 11 条用例
│   └── test_paper_api.py        # M3 组卷接口 13 条用例
├── data/                 # 测试数据
│   ├── login_data.json
│   ├── question_data.json
│   └── cases/            # ✨ 三模块外置用例（题库18/考试16/成绩15）
├── utils/                # 自动化测试工具包
│   ├── utils.py          # 浏览器/JSON/弹窗/API 客户端/日志工具
│   ├── db_util.py        # ✨ 测试脚本数据库工具（pymysql 直连校验）
│   ├── wait_utils.py     # ✨ 统一显式等待封装（替代 time.sleep）
│   └── __init__.py       # 统一导出
├── backend/              # 被测业务后端（FastAPI，对标 Trae 的 backend/）
│   └── config/
│       └── database.py   # ✨ 业务后端数据库连接/建表/种子数据（MySQL）
├── exam_system/          # FastAPI 应用入口与静态前端
│   ├── server.py         # 业务接口（缺陷开关在此）
│   ├── run_server.py
│   └── static/           # 8 个带 data-testid 的页面（含 users.html）
├── log/                  # 运行日志（info/error 分级）
├── screenshot/           # 失败自动截图
├── report/               # Allure 结果与报告
├── config.py             # 全局配置（加载两个 YAML + 环境变量覆盖）
├── config.yaml           # 全局配置（账号/地址/浏览器/缺陷模式）
├── config/
│   └── config.yaml       # ✨ 数据库配置独立文件
├── main.py               # ✨ 统一运行入口（--all/--clean/--test/--report/--mode）
├── pytest.ini
├── requirements.txt
├── .github/workflows/ci.yml  # Git 持续集成（GitHub Actions + SMTP 邮件通知）
├── 缺陷报告.md
└── README.md
```

> 说明：清单模板中的 `backend/tiku.db`（SQLite）在本项目中替换为 MySQL `exam_db`（端口 3307），因为实训要求 pymysql 数据层校验；`backend/config/database.py` 承担与模板相同的“业务后端数据库连接”职责。

---

## 三、评分标准对照（90+ 达成情况）

### 基础必做

| 序号 | 要求 | 落实情况 |
| --- | --- | --- |
| 1 | 目录结构 base/page/scripts/data/log/screenshot/report/config.py/utils.py | 完整具备 |
| 2 | 基类二次封装定位、输入、点击，加入日志 | `base/base_page.py`，每个动作记录 info，超时记录 error |
| 3 | utils：浏览器获取/关闭、读取 JSON、获取弹窗文本 | `utils/__init__.py` 中 `get_browser` / `close_browser` / `read_json` / `get_alert_text` |
| 4 | PO 模式封装登录页、题库页、组卷页、答题页、成绩页、用户管理页 | `page/` 下 7 个页面对象 |
| 5 | 数据驱动：登录 JSON 参数化；新增试题参数化 | `data/login_data.json`（4 条）、`data/question_data.json`（4 条），另有三模块 `data/cases/*.yaml` 共 49 条 |
| 6 | logging 完整日志（info/error/debug）；`TimedRotatingFileHandler` 按天轮转保留 7 天；Allure 标题/优先级/step | 统一 `check()` 记录断言失败，`ApiClient`/`DBUtil` 记录请求与 SQL，失败写 ERROR |
| 7 | Git 管理；Git 持续集成 + 构建后邮件发送 Allure | 已 `git init` 并绑定 GitHub 仓库；`.github/workflows/ci.yml` 配置测试执行、Allure 报告与邮件通知，详见第十六节 |

### 超额加分（90+ 核心）

| 加分项 | 落实情况 |
| --- | --- |
| 失败用例自动截图并嵌入 Allure | `scripts/conftest.py` 的 `pytest_runtest_makereport` 钩子，失败时截图 + 页面源码一同 attach |
| 浏览器与用例隔离 | `driver` 为 session 级 fixture：**整个测试进程只打开一次 Chrome**，全程单窗口不反复弹窗；`api` 仍为 function 级；数据隔离由各测试类 `setup_method` / `teardown_method` 调用 `/api/test/reset` 保证 |
| UI + 接口混合断言 | 每个核心用例均先 Selenium 操作 UI，再 requests 调后端接口校验数据库真实数据，避免前端渲染 bug 误判 |
| **数据层校验（额外加分）** | `utils/db_util.py` 直连 MySQL：测试前造数据、提交考试后查 `exam_record` 成绩断言、测试后清理脏数据；`scripts/test_db_assert.py` 实现 UI+接口+数据库三重断言 |
| 完整缺陷文档（3-5 个真实缺陷） | 实测并复现 3 个缺陷，详见 `缺陷报告.md`，含 ID/模块/步骤/实际/预期/严重等级/截图 |
| **发现→修复→回归闭环（额外加分）** | 后端缺陷模式开关：`scripts/test_defects.py` 在缺陷模式复现 3 个缺陷，`scripts/test_fix_verification.py` 切到修复模式验证 3 处约束已修复，用例间自动恢复模式互不污染 |

---

## 四、系统业务流程分析（报告 2.2 章节素材）

1. **登录流程**：前端 Vue 页面输入账号密码 → axios 调用 `/api/user/login`；后端校验账号密码，生成 JWT token；前端将 token 存入 localStorage；后续请求头携带 `Authorization: Bearer <token>`。
2. **教师新增试题流程**：填写试题表单 → 前端参数校验 → `POST /api/question/add`；后端校验题干非空、答案匹配题型；写入 `question` 表；返回 `question_id`；前端刷新列表。
3. **教师组卷发布流程**：创建试卷 → 添加试题并设置分值 → 保存；后端校验各题分值合计等于试卷总分；调用发布接口修改 `status=1`；业务约束：已发布试卷禁止编辑题目。
4. **学生参加考试流程**：选择试卷 → `GET /api/exam/start`；后端校验试卷状态、考试时间、是否已考；返回题目与 `expire_time`；学生作答 → `POST /api/exam/submit`；后端判分写入成绩表并返回分数；前端跳转成绩页。

### 数据库关键表说明（报告素材）

系统涉及 5 张核心表，均由 FastAPI 后端真实读写 MySQL `exam_db`，测试脚本直连同一库做数据层校验：

| 表名 | 关键字段 | 说明 |
| --- | --- | --- |
| `user` | id、username、password_hash、role | 用户与角色（student / teacher / admin） |
| `question` | id、question_type、title、options、answer、analysis | 试题主表 |
| `exam_paper` | id、paper_name、exam_duration、total_score、status | 试卷主表，status：0 未发布 / 1 已发布 / 2 已下架 |
| `paper_question_rel` | paper_id、question_id、score | 试卷与试题中间表，记录每题分值 |
| `exam_record` | user_id、paper_id、score、submit_time、expire_time | 学生考试记录与成绩 |

> 这 5 张表由被测后端（FastAPI）通过 `exam_system/server.py` 的数据访问层真实读写；测试脚本再通过 `utils/db_util.py` 独立连接同一个库做数据层校验，形成 UI + 接口 + 数据库三重断言。

---

## 五、页面 ↔ 模块 ↔ 接口对照

| 模块 | 主要页面 | 关键接口 |
| --- | --- | --- |
| M1 用户与权限 | 登录页、首页 | `/api/user/login`、`/logout` |
| M2 题库试题管理 | 题库列表页 | `/api/question/list`、`/add`、`/update`、`/del` |
| M3 试卷组卷管理 | 试卷列表页 | `/api/exam_paper/create`、`/add_question`、`/status` |
| M4 在线考试作答 | 我的考试列表页、答题页 | `/api/student/paper_list`、`/api/exam/start`、`/api/exam/submit` |
| M5 成绩管理 | 成绩列表页 | `/api/student/my_score`、`/api/teacher/score_list` |
| M6 后台用户管理 | 用户管理页 `users.html` | `/api/admin/user/list`、`/add`、`/reset_pwd` |

---

## 六、UI + 接口 + 数据库三重断言示例（代码节选）

```python
from utils.db_util import DBUtil

# 测试前：DBUtil 清理脏数据 / 造数据
DBUtil.clean_test_data()
DBUtil.execute_sql("INSERT INTO question(...) VALUES(...)")

# 1. UI：学生完成整套考试并提交
page.submit_exam()
ui_score = page.get_final_score()
assert ui_score == 100

# 2. 接口：调用后端查询成绩
api.login("student01", "123456")
api_score = api.get("/student/my_score")["data"][0]["score"]
assert api_score == 100

# 3. 数据库（数据层校验加分点）：直连 MySQL 查 exam_record 表
record = DBUtil.assert_exam_score(student_id, paper_id, expected_score=100)
assert record["submit_time"] is not None

# 测试后：清理脏数据，保证用例隔离
DBUtil.execute_sql("DELETE FROM exam_record WHERE user_id=%s", (student_id,))
```

> 意义：UI 只能看到页面展示；接口验证业务返回；直连数据库验证真实落库结果，三层校验让数据一致性问题无处遁形，比单纯点页面更高一级。

---

## 七、日志与报告产物

- 运行日志：`log/automation.log`、`log/pytest.log`、`log/server_console.log`（INFO 记录关键动作，DEBUG 记录请求/SQL，ERROR 记录失败与断言异常；`utils/utils.py` 使用 `TimedRotatingFileHandler` 按天轮转、保留最近 7 天）
- 失败截图：`screenshot/FAIL_*.png`
- Allure 原始结果：`report/allure-results/`
- Allure 报告：`report/allure-report/`（执行 `allure generate` 后生成）

**Allure 报告的四项专业配置**（答辩看点多）：

1. **Environment 面板**：`config/environment.properties` 记录系统版本、被测地址、OS/Python/Chrome/MySQL 版本、框架与执行命令；`conftest.py` 的 `pytest_sessionfinish` 钩子在每次测试后复制到 `allure-results/`（因为 `pytest.ini` 的 `--clean-alluredir` 会清空该目录）。
2. **Behaviors 按模块统计**：`conftest.py` 的 `pytest_runtest_setup` 给每条用例设置唯一 story（用例名），各测试类只用 `@allure.feature` 标记模块，不重复打 story，确保六大模块用例数与用例清单严格一致。
3. **Categories 缺陷归类**：`config/categories.json` 把 3 条失败按 `[BUG-00x]` 标记归入「预期缺陷（按设计失败）」，非预期失败用负向正则排除，报告显示「预期缺陷 3 / 非预期失败 0」。
4. **Trend 趋势图**：`main.py` 的 `keep_history()` / `save_history_backup()` 把各轮 history 备份到 `report/allure-history/`（不受 `--clean` 影响），连跑几轮后 Overview 出现通过率曲线，体现稳定性。

> 中文 Environment 字段在 Allure 2.x 下会出现编码乱码，故配置文件使用英文 key/value，保证报告显示正常。

---

## 八、选题复杂度论证（答辩/审批用）

本系统对标仓库范例“基础信息管理、产品入库、产品出库”，业务复杂度相当甚至更高，逐条对比如下：

| 本系统业务约束 | 仓库范例对应约束 | 复杂度对比 |
| --- | --- | --- |
| 被试卷引用的试题禁止删除（引用完整性） | 产品出库不能超库存 | 相当：都需跨表校验关联数据 |
| 试卷各题分值合计 = 试卷总分 | 入库数量与订单数量一致 | 相当：都需聚合计算后校验 |
| 已发布试卷禁止修改题目（状态流转门禁） | 单据审核后禁止修改 | 相当：都有状态机约束 |
| 考试超时禁止提交、同一记录只能提交一次 | 物料编码不重复、出库单不能重复 | 相当：都是唯一性与时间窗口校验 |

此外本系统还叠加了**多角色权限矩阵**（学生/教师/管理员）、**JWT 认证**、**前后端分离交互**，并要求 UI 操作后校验数据库真实落库，测试设计难度不低于范例。

## 九、可测试性设计论证（创新点说明）

本系统并非普通业务系统，而是**为自动化测试设计过的系统**，体现在：

1. **所有交互元素带 `data-testid`**：8 个前端页面共 60+ 个稳定定位标识，PO 不依赖易变的文案/层级；
2. **错误提示具体化**：不写“操作失败”，而写“题目总分与试卷总分不一致（当前 30 分）”“该试题已被试卷引用，禁止删除”，断言可精确匹配；
3. **统一 `{code,message,data}` 返回格式**：接口断言标准化，UI + 接口 + DB 三层校验可复用；
4. **测试友好接口**：`/api/test/reset` 一键重置、`/api/test/snapshot` 快照、`/api/test/force_expire` 构造超时场景，让用例隔离与缺陷复现变得可靠；
5. **seed 账号齐全**：教师/学生/管理员三套账号开箱即用，无需人工造账号；
6. **自动化测试直连数据库**：`utils/db_util.py` 实现数据层校验，形成“UI + 接口 + 数据库”三重断言，对应评分标准“工具应用灵活、有优化创新”。

## 十、一键运行说明

唯一入口是 `main.py`，旧的两个 bat 脚本已删除，避免跑错入口。

```bash
python main.py --all          # 清理 → 启动/复用服务 → 执行测试 → 生成报告
python main.py --clean        # 只清理旧报告/日志/截图
python main.py --report       # 只生成报告
```

MySQL 需先启动（3307）；FastAPI 可由 `main.py --all` 自动启动或复用。Git Bash 下也可单独使用 `bash tools/run_allure.sh` 生成报告。

---

## 十一、配置驱动（YAML）说明

配置拆成两个 YAML，均由 `config.py` 加载：

- 根目录 `config.yaml`：服务地址、浏览器、账号、缺陷模式、日志格式
- `config/config.yaml`：数据库配置（单独维护，便于 CI/环境切换）

```yaml
# config.yaml
server:  { base_url: "http://127.0.0.1:8000" }
browser: { headless: true, explicit_wait: 10, driver_path: "" }
accounts: { teacher: { username: "teacher01", password: "123456" } }

# config/config.yaml
database: { host: "127.0.0.1", port: 3307, user: "root", database: "exam_db" }
```

**优先级**：环境变量 > YAML（`config/config.yaml` 的数据库段优先） > 代码默认值。

```bash
# 本地：直接改 config.yaml
# CI：用环境变量覆盖（GitHub Actions 已这样用）
export EXAM_MYSQL_PORT=3306
export EXAM_MYSQL_PWD=123456
export EXAM_BASE_URL=http://127.0.0.1:8000
```

验证用例：`scripts/test_config_driven.py`（TC_CFG_001/002），确认改 yaml 即改测试行为。

---

## 十二、缺陷模式开关与修复闭环

被测系统内置**缺陷模式开关**，让同一套系统既能复现缺陷、又能验证修复：

```yaml
# config.yaml
defect_mode: true    # true=保留3个植入缺陷；false=启用业务约束（修复后）
```

三种切换方式：

```bash
# 1. 改 config.yaml（需重启靶场）
# 2. 环境变量：EXAM_DEFECT_MODE=false
# 3. 运行时接口（测试用，无需重启）
curl -X PUT http://127.0.0.1:8000/api/test/defect_mode -H "Content-Type: application/json" -d '{"defect_mode":false}'
```

两套用例形成闭环：

| 用例文件 | 模式 | 预期结果 |
| --- | --- | --- |
| `scripts/test_defects.py` | 缺陷模式（默认） | 3 failed —— 成功复现 BUG-001/002/003 |
| `scripts/test_fix_verification.py` | 修复模式（自动切换并恢复） | 3 passed —— 验证 3 处约束已修复 |

修复内容：

- **BUG-001**：`add_question` / `remove_question` 在修复模式下校验 `paper.status != 1`，否则返回“已发布试卷禁止修改题目”
- **BUG-002**：`question_del` 在修复模式下校验 `paper_question_rel` 引用，否则返回“该试题已被试卷引用，禁止删除”
- **BUG-003**：`exam_submit` 在修复模式下校验 `datetime.now() <= expire_time`，否则返回“考试时间已结束，无法提交”

> 修复验证用例的 `teardown_method` 会自动切回缺陷模式，因此两套用例可以放心地在同一轮 `pytest -q` 中混跑，互不干扰。

---

## 十三、main.py 统一运行入口

```bash
# 全流程：清理旧证据 → 启动/复用靶场 → 执行测试 → 生成报告（推荐，CI 同款）
python main.py --all

# 分步骤执行
python main.py --clean         # 清理 report/allure-*、log/*.log、screenshot/*.png、缓存
python main.py --server        # 前台启动靶场
python main.py --test          # 执行全部 pytest 用例
python main.py --report        # 生成 Allure 报告
python main.py --report-server # 启动本地静态服务查看 Allure 报告（自动打开浏览器）

# 运行时切换模式（无需重启服务）
python main.py --mode defect   # 缺陷模式：3 个缺陷可复现（默认）
python main.py --mode fixed    # 修复模式：业务约束全部启用
python main.py --all --mode fixed  # 切到修复模式后跑全流程
```

退出码约定：`0` 成功/仅预期缺陷复现，`1` 存在非预期失败，`2` 服务或环境异常。`main.py` 的 `--all` 与 `--test` 会先调用 `start_mysql()` 与 `start_server()` 自动拉起依赖服务；GitHub Actions `.github/workflows/ci.yml` 调用 `python main.py --all`。

---

## 十四、测试用例设计说明（报告直接可用）

### 14.1 分模块测试思路

| 模块 | 测试思路 | 关键覆盖 | 主要用例 |
| --- | --- | --- | --- |
| M1 用户与权限 | 按 teacher/student/admin/none 四种角色交叉验证；未登录断言 HTTP 401，越权断言 HTTP 403 | JWT 登录、角色隔离、登录后跳转 | `test_login.py`、`test_data_driven.py` 权限类用例 |
| M2 题库试题管理 | 正常新增 + 题型/答案/选项/长度异常 + 分页搜索 + 删除；UI 提示、接口返回与数据库落库三重校验 | 单选/多选/判断题答案规则、题干 1–500、解析 ≤200 | `test_question.py`、`data/cases/question_cases.yaml`（Q001–Q018）、`test_db_assert.py` |
| M3 试卷组卷管理 | 创建 → 组卷 → 校验分值合计 → 发布 → 状态流转；覆盖已发布试卷保护 | 总分一致、重复进入、发布后禁改 | `test_paper.py`、`test_fix_verification.py::FIX-001` |
| M4 在线考试作答 | 进入考试、答题、提交、重复提交、超时提交；用 `@LAST_RECORD@` 等占位符串联数据 | 试卷状态、唯一提交、expire_time 服务端校验 | `test_exam.py`、`data/cases/exam_cases.yaml`（E001–E016）、`FIX-003` |
| M5 成绩管理 | 学生查个人成绩、教师查班级成绩、成绩与 `exam_record` 直连核对 | 成绩 100/0、未提交无成绩、用户名回显 | `test_db_assert.py`、`data/cases/score_cases.yaml`（S001–S015） |
| M6 后台用户管理 | 管理员查看列表、新增账号、重置密码；参数校验与权限矩阵；UI/接口/数据库三重校验 | 用户名 4–20 字母数字、密码 6–20、手机号 11 位、越权 403/未登录 401 | `scripts/test_user_admin.py`（U001–U010）、`page/user_page.py` |

### 14.2 等价类与边界值表

| 测试对象 | 有效等价类 | 无效等价类 | 边界值设计 | 预期结果 | 对应用例 |
| --- | --- | --- | --- | --- | --- |
| 题干长度 | 1–500 字 | 空串、>500 字 | 0 / 1 / 500 / 501 字 | 0 与 501 拒绝并提示“题干长度必须为 1-500 字” | Q004–Q007 |
| 解析长度 | 0–200 字 | >200 字 | 200 / 201 字 | 201 字拒绝并提示“解析不能超过 200 字” | Q014 |
| 单选答案 | 0 ≤ index < 选项数 | 越界、非整数 | 0、末位下标、越界值 | 越界拒绝 | Q008 |
| 多选答案 | 列表，2 ≤ 数量 < 选项数 | 少于 2 个、全选 | 1 个、2 个、全选 | 1 个/全选拒绝 | Q009/Q010 |
| 判断答案 | 0 或 1 | 其它整数 | 0、1、5 | 5 拒绝 | Q011 |
| 选项内容 | 非空且互不重复 | 空串、重复值 | 单空、双重复 | 均拒绝并给出具体提示 | Q012/Q013 |
| 试卷组卷 | 题目分值合计 = 试卷总分 | 合计不一致 | 60/60、30/60 | 一致可发布，不一致拒绝发布 | `test_paper.py` |
| 试卷状态 | status=1 可进入 | status=0/2、不存在 | 1、2、999 | 非已发布拒绝并提示 | E003–E005 |
| 考试提交 | 首次提交且未超时 | 重复提交、超时提交 | 第一次/第二次、expire_time 前后 | 重复与超时均拒绝（修复模式） | E010/E012 |
| 权限 | 角色与接口匹配 | 角色不匹配、未登录 | teacher/student/admin/none | 越权 403、未登录 401 | Q015/Q016、E002/E013、S003/S014 |
| 成绩存在性 | 已提交有成绩 | 未提交无成绩 | score=100/0/null | 与 `exam_record` 数据库记录一致 | S002/S007/S011/S012 |

### 14.3 缺陷清单摘要

详细复现步骤、影响分析与截图见 `缺陷报告.md`；用例已用 `@allure.issue` 关联同一编号。

| 缺陷 ID | 模块 | 严重等级 | 实际 vs 预期 | Allure 标记 | 修复验证 |
| --- | --- | --- | --- | --- | --- |
| BUG-001 | M3 试卷组卷 | Critical | 已发布试卷仍可加题；应拒绝并保持题目不变 | `@allure.issue("BUG-001")` | FIX-001（数据库核对关联数仍为 3） |
| BUG-002 | M2 题库管理 | Critical | 被引用试题仍可删除；应拒绝并保持关联 | `@allure.issue("BUG-002")` | FIX-002（试题 1 与关联关系仍在） |
| BUG-003 | M4 在线考试 | Blocker | 超过 `expire_time` 仍可提交并写入成绩；应拒绝 | `@allure.issue("BUG-003")` | FIX-003（数据库 `submit_time` 为 NULL） |

### 14.4 截图与证据清单

失败截图由 `scripts/conftest.py` 在用例失败时自动保存并嵌入 Allure；关键成功画面可在 Page Object 中调用 `page.screenshot(name)` 手动留存。

| 证据项 | 文件/位置 | 用途 |
| --- | --- | --- |
| 登录成功/失败 | `screenshot/login_ok.png`、`login_fail.png` | 证明 UI 登录与错误提示 |
| 新增试题成功 | `screenshot/question_add_ok.png` | 证明表单提交与页面提示 |
| 非法试题被拒 | `screenshot/FAIL_*Q_ADD_004.png` | 证明参数校验提示 |
| 组卷发布成功 | `screenshot/paper_publish_ok.png` | 证明分值校验与状态流转 |
| 满分提交与成绩页 | `screenshot/exam_full_score.png` | 证明 UI 分数与成绩页一致 |
| 三重断言证据 | Allure 附件 `exam_record 数据库记录` | 证明 UI/接口/数据库分数一致 |
| BUG-001/002/003 | `screenshot/FAIL_test_bug_00*.png` | 3 个缺陷的失败截图与页面源码 |
| FIX-001/002/003 | Allure `缺陷修复验证` 分类 | 证明修复后约束生效 |
| 全量报告 | `report/allure-report/index.html` | 汇总用例、步骤、附件与趋势 |

---

## 十五、课程设计评分细则对照

对照《课程设计作品》评分细则（分析测试需求与编制计划 20 分 / 设计测试用例 30 分 / 执行测试用例 40 分 / 编写测试报告 10 分）逐项列出对应产物：

| 评分项 | 分值 | 对应产物 | 达标情况 |
| --- | ---: | --- | --- |
| 分析测试需求、编制测试计划 | 20 | `测试计划.md`（含 WBS 工作分解结构、测试范围、测试环境、进度里程碑、准入准出准则、风险对策） | 六模块范围明确、WBS 逐级分解、计划可执行 |
| 设计测试用例 | 30 | `测试用例.md`、`base/base_page.py`、`utils/utils.py`、`utils/db_util.py`、`page/` 7 个 PO、`scripts/` 13 个测试脚本、`data/` JSON + YAML 数据驱动 | 工具类/基类/PO/Selenium/数据驱动齐备；114 条用例，六模块各 ≥15（15/23/15/18/18/15），含 2 条 Selenium 端到端业务流程 |
| 执行测试用例 | 40 | `main.py`、`pytest.ini`、`config.py` 分级日志、`report/allure-report/`（Environment/Categories/Trend/Behaviors）、`缺陷报告.md`、`.github/workflows/ci.yml`、GitHub 仓库 | 114 条执行：111 passed + 3 个按设计复现的预期缺陷；失败自动附加截图/源码/日志片段；Categories 显示「预期缺陷 3 / 非预期失败 0」；3 个缺陷完成发现→修复→回归闭环；Git push/定时触发 CI 并通过 SMTP 邮件发送结果摘要与缺陷报告 |
| 编写测试报告 | 10 | `测试报告.md`、`缺陷报告.md`、`report/allure-report/index.html` | 结果统计、缺陷分析、质量结论与改进建议完整 |

**实训硬性要求核对**：至少覆盖三大模块且每模块 ≥15 条（本项目覆盖 6 个模块，均 ≥15）✅；构建工具类 ✅；构建基类 ✅；PO 模式封装页面对象 ✅；数据驱动技术 ✅；日志配置 ✅；Allure 生成测试报告 ✅；Git + GitHub Actions 持续集成 ✅。

---

## 十六、Git 持续集成与邮件通知配置

### 16.1 将项目推送到远程仓库（Git 触发 CI）

```bash
git status
git add .
git commit -m "feat: 自动化测试框架 + Git 持续集成与邮件通知"
git branch -M master
git remote add origin https://github.com/yanyanenen/exam-auto-test.git
git push -u origin master
```

推送后 `.github/workflows/ci.yml` 自动触发，覆盖四种触发方式：

| 触发方式 | 说明 |
| --- | --- |
| `push` | 推送到 `main` / `master` 分支时自动构建 |
| `pull_request` | 提交 PR 时自动回归 |
| `schedule` | 每天 1–17 点每隔 3 小时定时构建（cron `0 1-17/3 * * *`，UTC） |
| `workflow_dispatch` | 在 GitHub Actions 页面手动点击 Run workflow |

### 16.2 邮箱发送配置（GitHub Secrets）

在仓库 **Settings → Secrets and variables → Actions → New repository secret** 中添加：

| Secret 名称 | 示例值 | 说明 |
| --- | --- | --- |
| `MAIL_SERVER` | `smtp.qq.com` | SMTP 服务器；163 邮箱为 `smtp.163.com` |
| `MAIL_PORT` | `465` | SSL 端口，常用 465（或 587） |
| `MAIL_USERNAME` | `yourname@qq.com` | 发件邮箱账号（同时作为是否发送邮件的开关） |
| `MAIL_PASSWORD` | `xxxxxxxxxxxxxxxx` | 邮箱**授权码**，不是登录密码 |
| `MAIL_TO` | `teacher@school.edu` | 收件人，多个用英文逗号分隔 |
| `MAIL_FROM` | `yourname@qq.com` | 邮件显示发件人 |

> 未配置 `MAIL_USERNAME` 时，第 11 步“邮件发送测试结果”自动跳过，其余构建与报告步骤不受影响；账号和授权码只存在 GitHub Secrets 中，不写入代码。

CI 流程：`checkout → Python/依赖 → 安装中文字体 → setup-chrome@v2（同步安装 Chrome 与 ChromeDriver）→ 启动 FastAPI（init_db 自动建库建表）→ python main.py --all → 统计 JUnit XML → 安装 JDK + Allure CLI 生成报告 → 归档证据 → SMTP 邮件`。

邮件内容包含：仓库/分支/构建号、构建状态、用例统计（总数/通过/失败/跳过/预期缺陷/非预期失败）、本次 CI 运行链接、Allure 报告查看方式，并附 `report/pytest-results.xml` 与 `缺陷报告.md`；3 个 BUG 用例按设计失败视为预期复现，非预期失败为 0 时构建成功。

> CI 环境变量：`EXAM_MYSQL_HOST/PORT/USER/PWD/DB`、`EXAM_BASE_URL`、`EXAM_HEADLESS=true`、`EXAM_EXPLICIT_WAIT=25`、`EXAM_TEST_MODE=1`、`EXAM_CHROME_BIN`、`EXAM_CHROMEDRIVER`。构建与运行环境差异的排查记录见 `测试报告.md` 第八节。

**说明**：`origin` 当前指向 GitHub 仓库 `https://github.com/yanyanenen/exam-auto-test.git`，推送后由 `.github/workflows/ci.yml` 自动执行云端构建；推送命令为 `git push -u origin master`。

---

## 十七、答辩高频问题速查

| 关注点 | 回答要点与证据位置 |
| --- | --- |
| 工具类与基类职责（Q11） | `base/base_page.py` 负责页面元素定位、输入、点击、等待与失败日志；`utils/utils.py` 提供浏览器、HTTP、日志、断言 `check()`、JSON/YAML 读取；`utils/db_util.py` 负责数据库校验；`utils/wait_utils.py` 负责显式等待。新增一个页面只需新增 `page/` 下 1 个 PO + 对应测试脚本，工具类零改动；后续可按单一职责进一步拆分为 `logger.py` / `driver.py` / `api_client.py` / `assert_helper.py` / `data_reader.py` |
| 定位策略与不用绝对 XPath（Q13） | 优先 `data-testid`（稳定、与文案/样式解耦），其次 `id` / `name` / 语义化 `css`，最后相对 `xpath`；绝对 XPath 强依赖 DOM 层级，前端一改即失效。定位失败时 `find_element` 记录超时定位符，失败钩子额外附上截图、页面源码与最近 60 行日志（Q20） |
| 去掉断言还会过吗（Q15） | 不会：`check()` 失败即 `raise AssertionError`，用例判定完全依赖断言；关键路径采用 UI + 接口 + 数据库三重断言，不是只看页面提示 |
| 工具方法契约（Q16） | `check(condition, msg)` 无返回值、失败抛 `AssertionError`；`wait_until(predicate, description, timeout)` 返回首个非 None 结果、超时抛 `TimeoutError`；`ApiClient.request()` 返回响应 JSON 字典并记录 HTTP 状态；`DBUtil.query_one()` 返回字典或 None，异常写入 ERROR 日志 |
| 等价类/边界值与异常场景（Q5/Q6/Q7/Q8） | 用户名 4–20 位、密码 6 位以上、手机号 11 位、试卷时长与总分取值范围均在 `data/cases/*.yaml` 中按有效/无效等价类与边界值组织；异常场景另覆盖特殊字符 `'"><script>`、超长题干、空白输入、重复提交、越权访问与停用账号，详见 `测试用例.md` |
| 验证码处理（Q18） | 靶场测试环境通过 `/api/test/defect_mode` 与 `EXAM_TEST_MODE` 提供可测试性开关，关闭验证码/固定万能码；生产环境若启用验证码，应通过测试环境开关或打码接口解决，不应在自动化脚本中硬编码绕过 |
| 用例顺序与幂等（Q19） | 每例 `setup/teardown` 调用 `/api/test/reset` + `DBUtil` 清理，session 级 driver 每次重新登录；可用 `pytest-randomly` / `pytest-repeat` 验证原顺序、随机顺序与重复执行结果一致，详见 `测试计划.md` §4.1 |
| 持续集成与红灯处理（Q22/Q23） | GitHub Actions 四种触发方式、11 个步骤与 Secrets 配置见第十六节；遇到“本地过、CI 挂”按 `环境 → 数据 → 脚本 → 产品` 归因，完整案例与修复过程见 `测试报告.md` 第八节 |
| 能力边界与投入产出（Q26/Q29/Q30） | 性能、兼容性（仅 Chrome）、安全渗透、移动端、并发均未覆盖并附后续计划，见 `测试计划.md` §2.2；适合自动化与适合手工的分工见 `测试计划.md` §4.2 |
| 缺陷定级与质量结论（Q25/Q27/Q28） | 按“影响面 × 严重度”定级，BUG-003 因破坏考试公平性定级 Blocker；通过率 ≠ 没问题，须结合缺陷发现率与未覆盖范围评价；失败归因四步法见 `测试计划.md` §7 与 `测试报告.md` 第八节 |
