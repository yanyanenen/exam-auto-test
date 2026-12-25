pipeline {
    agent any

    tools { jdk 'JDK17' }

    // 构建前可填写测试报告接收邮箱；SMTP 账号/授权码在 Jenkins 系统设置或 Credentials 中维护
    parameters {
        string(name: 'MAIL_TO', defaultValue: 'team@example.com',
               description: '自动化测试报告接收邮箱（多个用英文逗号分隔）')
    }

    // 对齐课程设计持续集成要求：每天 1-17 点每隔 3 小时轮询代码仓库
    triggers {
        pollSCM('H 1-17/3 * * *')
    }

    environment {
        PYTHON          = 'python'
        EXAM_BASE_URL   = 'http://127.0.0.1:8000'
        EXAM_TEST_MODE  = '1'
        MYSQL_BIN       = 'D:\\MySQL\\bin'
        MYSQL_PORT      = '3307'
        MYSQL_USER      = 'root'
        MYSQL_PWD       = ''
    }

    stages {
        stage('1. Checkout') {
            steps { checkout scm }
        }

        stage('2. Install Dependencies') {
            steps {
                bat '''
                    %PYTHON% -m pip install --upgrade pip
                    %PYTHON% -m pip install -r requirements.txt
                '''
            }
        }

        stage('3. Prepare MySQL Data Directory') {
            steps {
                bat '''
                    if not exist ".mysql\\data" mkdir ".mysql\\data"
                    if not exist ".mysql\\my.ini" (
                        echo [mysqld] > .mysql\\my.ini
                        echo basedir=D:/MySQL >> .mysql\\my.ini
                        echo datadir=Z:/data >> .mysql\\my.ini
                        echo port=3307 >> .mysql\\my.ini
                        echo socket=127.0.0.1 >> .mysql\\my.ini
                        echo skip-name-resolve >> .mysql\\my.ini
                        echo mysqlx=0 >> .mysql\\my.ini
                        echo log-error=Z:/error.log >> .mysql\\my.ini
                        echo lower_case_table_names=1 >> .mysql\\my.ini
                    )
                '''
                powershell '''
                    subst Z: "$env:WORKSPACE\\.mysql" 2>$null
                    if (-not (Test-Path "Z:\\data\\auto.cnf")) {
                        & "D:\\MySQL\\bin\\mysqld.exe" --no-defaults --initialize-insecure `
                            --basedir="D:\\MySQL" --datadir="Z:\\data"
                    }
                '''
            }
        }

        stage('4. Start MySQL') {
            steps {
                powershell '''
                    $p = Get-Process mysqld -ErrorAction SilentlyContinue
                    if (-not $p) {
                        Start-Process -FilePath "D:\\MySQL\\bin\\mysqld.exe" `
                            -ArgumentList "--defaults-file=Z:\\my.ini" -WindowStyle Hidden
                    }
                    for ($i=0; $i -lt 40; $i++) {
                        $c = Get-NetTCPConnection -LocalPort 3307 -State Listen -ErrorAction SilentlyContinue
                        if ($c) { Write-Host "MySQL ready"; break }
                        Start-Sleep -Seconds 1
                    }
                '''
            }
        }

        stage('5. Grant DB Access') {
            steps {
                bat '''
                    "%MYSQL_BIN%\\mysql.exe" --protocol=tcp -h 127.0.0.1 -P %MYSQL_PORT% -u %MYSQL_USER% --skip-password -e "CREATE DATABASE IF NOT EXISTS exam_db DEFAULT CHARSET utf8mb4"
                '''
            }
        }

        stage('6. Start Exam System (FastAPI)') {
            steps {
                bat 'start /B %PYTHON% exam_system/run_server.py'
                powershell '''
                    for ($i=0; $i -lt 30; $i++) {
                        try {
                            $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/docs" -UseBasicParsing -TimeoutSec 2
                            if ($r.StatusCode -eq 200) { Write-Host "FastAPI ready"; break }
                        } catch {}
                        Start-Sleep -Seconds 1
                    }
                '''
            }
        }

        stage('7. Run Full Suite (main.py --all)') {
            steps {
                // main.py 统一执行 清理→测试→报告；仅预期缺陷失败时返回 0
                bat '%PYTHON% main.py --all'
            }
        }
    }

    post {
        always {
            script {
                // 统计结果写进邮件
                def passed = 0; def failed = 0; def total = 0
                if (fileExists('report/allure-results')) {
                    def files = findFiles(glob: 'report/allure-results/*-result.json')
                    total = files.length
                    files.each { f ->
                        def txt = readFile(f.path)
                        if (txt.contains('"status":"passed"')) passed++
                        if (txt.contains('"status":"failed"')) failed++
                    }
                }
                env.TEST_SUMMARY = "用例总数=${total}, 通过=${passed}, 失败=${failed}（其中3个为预期缺陷复现）"
            }
            allure includeProperties: false,
                   jdk: 'JDK17',
                   results: [[path: 'report/allure-results']]
            archiveArtifacts artifacts: 'screenshot/**/*.png, log/**/*.log, report/allure-results/**, 缺陷报告.md',
                             allowEmptyArchive: true
            // 只清理本项目的靶场进程，避免误杀 Jenkins 自身
            powershell 'Get-CimInstance Win32_Process -Filter "Name=\'python.exe\'" | Where-Object { $_.CommandLine -like "*run_server.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }'
            powershell 'Get-Process mysqld -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue'
        }
        success {
            emailext(
                subject: "【自动化测试】构建成功 - ${env.JOB_NAME} #${env.BUILD_NUMBER}",
                body: """
                    <h3>自动化测试构建成功</h3>
                    <p>项目：${env.JOB_NAME}　构建号：#${env.BUILD_NUMBER}</p>
                    <p><b>${env.TEST_SUMMARY}</b></p>
                    <p>Allure 报告：<a href="${env.BUILD_URL}/allure/">查看报告</a></p>
                    <p>注：defect 标记的 3 个用例为<strong>预期失败</strong>，用于复现系统真实缺陷，详见归档的《缺陷报告.md》。</p>
                """,
                mimeType: 'text/html', to: "${params.MAIL_TO}"
            )
        }
        failure {
            emailext(
                subject: "【自动化测试】构建失败 - ${env.JOB_NAME} #${env.BUILD_NUMBER}",
                body: """
                    <h3>自动化测试构建失败</h3>
                    <p>项目：${env.JOB_NAME}　构建号：#${env.BUILD_NUMBER}</p>
                    <p><b>${env.TEST_SUMMARY}</b></p>
                    <p>请查看 <a href="${env.BUILD_URL}/allure/">Allure 报告</a> 中的失败截图、页面源码与数据库记录附件。</p>
                """,
                mimeType: 'text/html', to: "${params.MAIL_TO}"
            )
        }
    }
}
