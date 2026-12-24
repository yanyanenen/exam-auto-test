"""
测试侧数据库工具类（加分项：数据层校验）。
仅用于自动化测试：测试前造数据、提交后查库断言、测试后清理脏数据。
【不参与业务逻辑】被测系统的业务读写在 exam_system/server.py 里。
"""
import time

import pymysql
from pymysql.cursors import DictCursor

import config
from .utils import log, check


class DBUtil:
    # 统一从 config（config.yaml + 环境变量覆盖）读取，避免多处硬编码
    HOST = config.MYSQL_HOST
    PORT = config.MYSQL_PORT
    USER = config.MYSQL_USER
    PASSWORD = config.MYSQL_PASSWORD
    DATABASE = config.MYSQL_DATABASE

    @classmethod
    def get_conn(cls):
        return pymysql.connect(
            host=cls.HOST, port=cls.PORT, user=cls.USER,
            password=cls.PASSWORD, database=cls.DATABASE,
            cursorclass=DictCursor, charset="utf8mb4", autocommit=False,
        )

    @classmethod
    def query_one(cls, sql, params=None):
        """查询单条，返回 dict；无记录返回 None。"""
        log.debug("DB 查询: %s params=%s", sql, params)
        conn = cls.get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
            log.debug("DB 查询结果: %s -> %s", sql, row)
            return row
        except Exception as exc:  # noqa: BLE001
            log.error("DB 查询失败: %s params=%s error=%s", sql, params, exc)
            raise
        finally:
            conn.close()

    @classmethod
    def query_all(cls, sql, params=None):
        log.debug("DB 查询: %s params=%s", sql, params)
        conn = cls.get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
            log.debug("DB 查询结果: %s -> %s 行", sql, len(rows))
            return rows
        except Exception as exc:  # noqa: BLE001
            log.error("DB 查询失败: %s params=%s error=%s", sql, params, exc)
            raise
        finally:
            conn.close()

    @classmethod
    def execute_sql(cls, sql, params=None):
        """执行 INSERT/UPDATE/DELETE，自动 commit / rollback。"""
        log.debug("DB 写入: %s params=%s", sql, params)
        conn = cls.get_conn()
        try:
            with conn.cursor() as cur:
                affected = cur.execute(sql, params)
            conn.commit()
            log.debug("DB 写入成功: %s 影响 %s 行", sql, affected)
            return True
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            log.error("DB 写入失败已回滚: %s params=%s error=%s", sql, params, exc)
            raise
        finally:
            conn.close()

    @classmethod
    def get_exam_score(cls, user_id, paper_id):
        """查询指定学生某试卷的成绩记录（核心数据层断言方法）。"""
        return cls.query_one(
            "SELECT score, submit_time, expire_time FROM exam_record "
            "WHERE user_id=%s AND paper_id=%s ORDER BY id DESC LIMIT 1",
            (user_id, paper_id),
        )

    @classmethod
    def count(cls, table, where="1=1", params=None):
        """统计匹配行数；table/where 由测试用例提供，禁止拼接外部输入。"""
        row = cls.query_one(f"SELECT COUNT(*) c FROM {table} WHERE {where}", params)
        return row["c"] if row else 0

    @classmethod
    def exists(cls, table, where, params=None):
        """判断记录是否存在。"""
        return cls.count(table, where, params) > 0

    @classmethod
    def get_user_id(cls, username):
        row = cls.query_one("SELECT id FROM user WHERE username=%s", (username,))
        return row["id"] if row else None

    @classmethod
    def get_question_id(cls, title):
        row = cls.query_one("SELECT id FROM question WHERE title=%s", (title,))
        return row["id"] if row else None

    @classmethod
    def wait_for_exists(cls, table, where, params=None, expected=True,
                        timeout=5, poll=0.1):
        """显式等待数据库记录出现/消失，替代用例里的 sleep 轮询。"""
        deadline = time.monotonic() + timeout
        while True:
            current = cls.exists(table, where, params)
            if current == expected:
                log.debug("DB 等待达成: %s WHERE %s -> exists=%s", table, where, current)
                return True
            if time.monotonic() >= deadline:
                log.error("DB 等待超时: %s WHERE %s, 期望 exists=%s 实际=%s",
                          table, where, expected, current)
                return False
            time.sleep(poll)

    @classmethod
    def assert_exists(cls, table, where, params=None, expected=True, timeout=0):
        """带日志的数据库存在性断言。"""
        if timeout:
            # wait_for_exists 达成期望时返回 True，与 expected 是否为 False 无关
            result = cls.wait_for_exists(table, where, params, expected, timeout)
        else:
            result = cls.exists(table, where, params) == expected
        return check(result,
                     f"数据库断言失败：{table} WHERE {where} 期望 exists={expected}",
                     context={"table": table, "where": where, "params": params})

    @classmethod
    def assert_exam_score(cls, user_id, paper_id, expected_score, timeout=5):
        """等待并断言考试成绩已按预期落库，返回记录供进一步断言。"""
        deadline = time.monotonic() + timeout
        record = None
        while True:
            record = cls.get_exam_score(user_id, paper_id)
            if (record and record["score"] == expected_score
                    and record["submit_time"] is not None):
                check(True, f"成绩已落库：user={user_id}, paper={paper_id}, score={expected_score}")
                return record
            if time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        check(False, f"成绩未正确落库：user={user_id}, paper={paper_id}, "
                     f"期望 score={expected_score}, 实际 {record}")
        return record

    @classmethod
    def clean_test_data(cls):
        """清理测试脏数据：DELETE 带标记的试题/试卷/考试记录。"""
        cls.execute_sql("DELETE FROM exam_record WHERE user_id IN (SELECT id FROM user WHERE username LIKE 'test_%')")
        cls.execute_sql("DELETE FROM paper_question_rel WHERE paper_id IN (SELECT id FROM exam_paper WHERE paper_name LIKE '测试%')")
        cls.execute_sql("DELETE FROM exam_paper WHERE paper_name LIKE '测试%'")
        cls.execute_sql("DELETE FROM question WHERE title LIKE '自动化测试%' OR title LIKE '非法%'")
        log.info("测试数据已清理")
