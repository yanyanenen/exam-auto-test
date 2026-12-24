"""
被测系统业务后端 - 数据库连接模块（对标 Trae 生成的 backend/config/database.py）
=============================================================================
本模块负责：MySQL 连接配置、建表 DDL、种子数据。
被测系统（FastAPI）所有业务读写都基于这里的连接。

注意：本项目用 MySQL（exam_db，端口 3307），不是 Trae 默认的 SQLite tiku.db。
连接参数统一读 config.py（config.yaml + 环境变量覆盖）。
"""
import json
import sys
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
import config

# ---------------------------------------------------------------------------
# 数据库连接参数（与 Trae 模板的 SQLALCHEMY_DATABASE_URL 等价）
# MySQL:  mysql+pymysql://root@127.0.0.1:3307/exam_db
# ---------------------------------------------------------------------------
MYSQL = dict(
    host=config.MYSQL_HOST,
    port=config.MYSQL_PORT,
    user=config.MYSQL_USER,
    password=config.MYSQL_PASSWORD,
    database=config.MYSQL_DATABASE,
    charset=config.MYSQL_CHARSET,
    cursorclass=DictCursor,
    autocommit=True,
)

# 建表 DDL（对应 user/question/exam_paper/paper_question_rel/exam_record 五张表）
DDL = [
    """CREATE TABLE IF NOT EXISTS user(
        id INT PRIMARY KEY AUTO_INCREMENT,
        username VARCHAR(50) UNIQUE NOT NULL,
        password VARCHAR(100) NOT NULL,
        role VARCHAR(20) NOT NULL,
        name VARCHAR(50), phone VARCHAR(20), enabled TINYINT DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS question(
        id INT PRIMARY KEY AUTO_INCREMENT,
        question_type VARCHAR(20) NOT NULL,
        title VARCHAR(500) NOT NULL,
        options JSON NOT NULL,
        answer JSON NOT NULL,
        analysis VARCHAR(200),
        difficulty VARCHAR(20)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS exam_paper(
        id INT PRIMARY KEY AUTO_INCREMENT,
        paper_name VARCHAR(50) NOT NULL,
        exam_duration INT NOT NULL,
        total_score INT NOT NULL,
        start_time DATETIME NOT NULL,
        end_time DATETIME NOT NULL,
        status TINYINT DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS paper_question_rel(
        paper_id INT NOT NULL,
        question_id INT NOT NULL,
        score INT NOT NULL,
        PRIMARY KEY(paper_id, question_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS exam_record(
        id INT PRIMARY KEY AUTO_INCREMENT,
        user_id INT NOT NULL,
        paper_id INT NOT NULL,
        score INT,
        submit_time DATETIME,
        expire_time DATETIME NOT NULL,
        answers JSON
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]


def get_conn():
    """获取数据库连接（被测系统所有读写都用它）。"""
    return pymysql.connect(**MYSQL)


def init_db():
    """创建数据库（若不存在）与全部表。服务启动时调用一次。"""
    conn = pymysql.connect(
        host=MYSQL["host"], port=MYSQL["port"], user=MYSQL["user"],
        password=MYSQL["password"], charset=MYSQL["charset"], autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{MYSQL['database']}` "
                f"DEFAULT CHARSET {MYSQL['charset']}")
            cur.execute(f"USE `{MYSQL['database']}`")
            for sql in DDL:
                cur.execute(sql)
    finally:
        conn.close()


def jdump(value):
    return json.dumps(value, ensure_ascii=False)


def reset_seed(conn):
    """清空并写入种子数据（/api/test/reset 调用），conn 由调用方传入。"""
    with conn.cursor() as cur:
        for table in ("exam_record", "paper_question_rel", "exam_paper", "question", "user"):
            cur.execute(f"DELETE FROM `{table}`")
        for table in ("user", "question", "exam_paper", "exam_record"):
            cur.execute(f"ALTER TABLE {table} AUTO_INCREMENT=1")

        for u in [
            ("teacher01", "123456", "teacher", "张老师", "13800000001"),
            ("student01", "123456", "student", "李同学", "13800000002"),
            ("admin01", "123456", "admin", "管理员", "13800000003"),
        ]:
            cur.execute(
                "INSERT INTO user(username,password,role,name,phone,enabled) "
                "VALUES(%s,%s,%s,%s,%s,1)", u)

        for ques in [
            ("single", "Python 中哪个关键字用于定义函数？",
             ["def", "func", "function", "define"], 0, "def 是定义函数的关键字", "easy"),
            ("multiple", "以下哪些属于 Python 内置数据类型？",
             ["int", "str", "list", "html"], [0, 1, 2], "html 不是内置数据类型", "medium"),
            ("judge", "Python 是解释型语言。",
             ["正确", "错误"], 0, "Python 通常由解释器执行", "easy"),
        ]:
            cur.execute(
                "INSERT INTO question(question_type,title,options,answer,analysis,difficulty) "
                "VALUES(%s,%s,%s,%s,%s,%s)",
                (ques[0], ques[1], jdump(ques[2]), jdump(ques[3]), ques[4], ques[5]))

        cur.execute(
            "INSERT INTO exam_paper(paper_name,exam_duration,total_score,start_time,end_time,status) "
            "VALUES('Python 基础测试',60,100,'2026-01-01 00:00:00','2027-12-31 23:59:59',1)")
        cur.execute(
            "INSERT INTO exam_paper(paper_name,exam_duration,total_score,start_time,end_time,status) "
            "VALUES('Python 进阶测验(未发布)',90,100,'2026-01-01 00:00:00','2027-12-31 23:59:59',0)")
        for qid, score in ((1, 40), (2, 30), (3, 30)):
            cur.execute(
                "INSERT INTO paper_question_rel(paper_id,question_id,score) VALUES(1,%s,%s)",
                (qid, score))
