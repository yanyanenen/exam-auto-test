"""
M6 后台用户管理：管理员账号列表、新增、参数校验、重置密码与权限矩阵。
UI + 接口 + 数据库三重断言，沿用项目既有的 reset_data 数据隔离机制。
"""
import allure
import pytest
import requests

import config
from page import UserPage
from utils import ApiClient, DBUtil, check

NEW_USER = "testuiadmin001"


@allure.feature("M6 后台用户管理")
class TestUserAdmin:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        DBUtil.execute_sql("DELETE FROM user WHERE username LIKE 'testui%'")
        with allure.step("前置：管理员接口登录"):
            self.api.login("admin01", "123456")

    def teardown_method(self):
        DBUtil.execute_sql("DELETE FROM user WHERE username LIKE 'testui%'")
        self.api.reset_data()

    @allure.title("U001 - 管理员用户列表：UI/接口/数据库三方一致")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_user_list_ui_api_db(self, admin_driver):
        page = UserPage(admin_driver)
        with allure.step("UI：用户管理页显示 3 个种子账号"):
            rows = page.get_rows(min_rows=3)
            check(len(rows) >= 3, "UI 用户列表应至少显示 3 行", context=len(rows))

        with allure.step("接口：/admin/user/list 返回 3 个用户"):
            users = self.api.get("/admin/user/list")["data"]
            check(len(users) == 3, "接口应返回 3 个用户", context=users)

        with allure.step("数据库：user 表记录数与接口一致"):
            count = DBUtil.count("user")
            check(count == len(users), "数据库用户数应与接口一致", context=count)

    @allure.title("U002 - 管理员新增学生账号成功并落库")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_add_user_success(self, admin_driver):
        page = UserPage(admin_driver)
        with allure.step("UI：填写表单新增学生账号"):
            page.open()
            page.add_user(NEW_USER, "123456", "student", "测试账号", "13800009999")
            msg = page.wait_message("新增成功")
            check("新增成功" in msg, "新增成功提示未出现", context=msg)

        with allure.step("接口：用户列表包含新账号"):
            users = self.api.get("/admin/user/list")["data"]
            check(any(u["username"] == NEW_USER for u in users),
                  "接口列表应包含新账号", context=users)

        with allure.step("数据库：新账号角色/姓名/手机号正确落库"):
            row = DBUtil.query_one(
                "SELECT role,name,phone FROM user WHERE username=%s", (NEW_USER,))
            check(row is not None, "新账号应写入 user 表")
            check(row["role"] == "student" and row["name"] == "测试账号"
                  and row["phone"] == "13800009999", "新账号字段落库错误", context=row)

    @allure.title("U003 - 重复用户名新增被拒且不落库")
    @allure.severity(allure.severity_level.NORMAL)
    def test_duplicate_username_rejected(self, admin_driver):
        DBUtil.execute_sql(
            "INSERT INTO user(username,password,role,name,enabled) "
            "VALUES(%s,'123456','student','已存在',1)", (NEW_USER,))
        page = UserPage(admin_driver)
        with allure.step("UI：用重复用户名新增，提示已存在"):
            page.open()
            page.add_user(NEW_USER, "123456", "student", "", "13800009999")
            msg = page.wait_message("该用户名已存在")
            check("该用户名已存在" in msg, "应提示用户名已存在", context=msg)

        with allure.step("接口：同样返回业务失败"):
            result = self.api.post("/admin/user/add", json={
                "username": NEW_USER, "password": "123456",
                "role": "student", "phone": "13800009999"})
            check(result["code"] != 0 and "已存在" in result["message"],
                  "接口应拒绝重复用户名", context=result)

        with allure.step("数据库：user 表中该用户名仍只有 1 条"):
            count = DBUtil.count("user", "username=%s", (NEW_USER,))
            check(count == 1, "重复新增不应产生第二条记录", context=count)

    @pytest.mark.parametrize("body,expected", [
        ({"username": "abc", "password": "123456", "role": "student"},
         "用户名 4-20 位字母数字"),
        ({"username": "testuipwd", "password": "123", "role": "student"},
         "密码 6-20 位"),
        ({"username": "testuiphone", "password": "123456", "role": "student",
          "phone": "123"}, "手机号必须为 11 位数字"),
    ], ids=["U004_short_username", "U005_short_password", "U006_bad_phone"])
    @allure.title("U004-U006 - 新增用户参数校验：{expected}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_add_user_invalid_params(self, body, expected):
        with allure.step(f"接口提交非法参数，期望提示：{expected}"):
            result = self.api.post("/admin/user/add", json=body)
            check(result["code"] != 0 and expected in result["message"],
                  f"应拒绝非法参数：{expected}", context=result)

        with allure.step("数据库：非法参数未写入 user 表"):
            check(DBUtil.get_user_id(body["username"]) is None,
                  "非法参数不应产生用户记录", context=body["username"])

    @allure.title("U007 - 管理员重置密码成功且数据库已更新")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_reset_password(self, admin_driver):
        uid = None
        with allure.step("前置：新增账号并把密码改成 888888"):
            result = self.api.post("/admin/user/add", json={
                "username": NEW_USER, "password": "123456", "role": "student"})
            check(result["code"] == 0, "前置新增账号失败", context=result)
            uid = DBUtil.get_user_id(NEW_USER)
            DBUtil.execute_sql("UPDATE user SET password='888888' WHERE id=%s", (uid,))
            row = DBUtil.query_one("SELECT password FROM user WHERE id=%s", (uid,))
            check(row["password"] == "888888", "前置密码修改失败")

        with allure.step("UI：点击该用户的重置密码按钮"):
            page = UserPage(admin_driver)
            page.open()
            page.reset_password(uid)
            msg = page.wait_message("重置成功")
            check("重置成功" in msg, "应提示重置成功", context=msg)

        with allure.step("数据库：密码已恢复为 123456"):
            row = DBUtil.query_one("SELECT password FROM user WHERE id=%s", (uid,))
            check(row["password"] == "123456", "密码未重置为默认值", context=row)

    @pytest.mark.parametrize("role,expected", [
        ("student", 403), ("teacher", 403), ("none", 401),
    ], ids=["U008_student_forbidden", "U009_teacher_forbidden", "U010_anonymous_unauthorized"])
    @allure.title("U008-U010 - 用户列表权限矩阵：{role} 期望 HTTP {expected}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_user_list_permission(self, role, expected):
        token = None
        if role != "none":
            account = config.ACCOUNTS[role]
            resp = requests.post(
                f"{config.API_BASE_URL}/user/login",
                json={"username": account["username"], "password": account["password"]},
                timeout=15)
            token = resp.json().get("data", {}).get("token")

        with allure.step(f"以 {role} 身份请求 /admin/user/list"):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            resp = requests.get(
                f"{config.API_BASE_URL}/admin/user/list", headers=headers, timeout=15)
            check(resp.status_code == expected,
                  f"{role} 应返回 HTTP {expected}", context=resp.status_code)

    @pytest.mark.parametrize("body,expected_msg", [
        ({"username": "admin@01", "password": "123456", "role": "student"},
         "用户名 4-20 位字母数字"),
        ({"username": "testui12345678901234567890", "password": "123456", "role": "student"},
         "用户名 4-20 位字母数字"),
        ({"username": "testuiedge", "password": "123456789012345678901", "role": "student"},
         "密码 6-20 位"),
    ], ids=["U011_special_char", "U012_long_username", "U013_long_password"])
    @allure.title("U011-U013 - 新增用户边界校验：{expected_msg}")
    @allure.severity(allure.severity_level.NORMAL)
    def test_add_user_more_invalid_params(self, body, expected_msg):
        with allure.step("接口提交边界参数"):
            result = self.api.post("/admin/user/add", json=body)
            check(result["code"] != 0 and expected_msg in result["message"],
                  f"应拒绝边界参数：{expected_msg}", context=result)

        with allure.step("数据库校验未写入"):
            check(DBUtil.get_user_id(body["username"]) is None,
                  "非法参数不应产生用户记录", context=body["username"])

    @allure.title("U014 - 重置不存在的用户返回失败")
    @allure.severity(allure.severity_level.NORMAL)
    def test_reset_nonexistent_user(self):
        with allure.step("对不存在的 user_id 执行重置密码"):
            result = self.api.put("/admin/user/reset_pwd", json={"user_id": 99999})
            check(result["code"] != 0 and "用户不存在" in result["message"],
                  "重置不存在的用户应失败", context=result)

    @allure.title("U015 - 新增用户接口权限矩阵（student / teacher / none）")
    @allure.severity(allure.severity_level.NORMAL)
    def test_add_user_permission_matrix(self):
        for role, expected in [("student", 403), ("teacher", 403), ("none", 401)]:
            token = None
            if role != "none":
                account = config.ACCOUNTS[role]
                resp = requests.post(
                    f"{config.API_BASE_URL}/user/login",
                    json={"username": account["username"], "password": account["password"]},
                    timeout=15)
                token = resp.json().get("data", {}).get("token")
            with allure.step(f"以 {role} 身份调用新增用户接口"):
                headers = {"Content-Type": "application/json"}
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                resp = requests.post(
                    f"{config.API_BASE_URL}/admin/user/add", headers=headers,
                    json={"username": "testuiperm", "password": "123456", "role": "student"},
                    timeout=15)
                check(resp.status_code == expected,
                      f"{role} 调用新增用户接口应返回 {expected}", context=resp.status_code)
