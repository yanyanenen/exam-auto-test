"""
【加分项】配置驱动示例：从 config.yaml 读取账号与服务地址，验证配置层生效。
说明：config.py 已统一加载 yaml，环境变量可覆盖，本用例验证"改 yaml 即改测试行为"。
"""
import allure
import pytest

import config
from utils import ApiClient
from page import LoginPage


@allure.feature("配置驱动（YAML）")
class TestConfigDriven:

    @allure.title("TC_CFG_001 - YAML 中的 teacher 账号可成功登录")
    @allure.severity(allure.severity_level.NORMAL)
    def test_yaml_account_login(self, driver):
        account = config.ACCOUNTS["teacher"]

        with allure.step(f"从 config.yaml 读取账号: {account['username']}"):
            allure.attach(str(account), name="yaml账号配置",
                          attachment_type=allure.attachment_type.TEXT)

        with allure.step("UI 使用该账号登录"):
            login = LoginPage(driver)
            login.open()
            login.input_text("id", "username", account["username"])
            login.input_text("id", "password", account["password"])
            login.click("css selector", '[data-testid="login-btn"]')
            login.wait_login_result()

        assert login.is_login_success(), "yaml 配置的教师账号应能登录成功"

    @allure.title("TC_CFG_002 - 数据库配置来自 YAML 且连接可用")
    @allure.severity(allure.severity_level.NORMAL)
    def test_yaml_database_config(self):
        from pathlib import Path
        import yaml
        from utils.db_util import DBUtil

        with allure.step("校验数据库配置已分离到 config/config.yaml"):
            db_config_file = Path(config.ROOT_DIR) / "config" / "config.yaml"
            assert db_config_file.exists(), "config/config.yaml 应存在"
            db_cfg = yaml.safe_load(db_config_file.read_text(encoding="utf-8"))
            assert "database" in db_cfg, "config/config.yaml 应包含 database 段"
            assert db_cfg["database"]["database"] == "exam_db"

        with allure.step("校验 config.py 读取的数据库参数"):
            assert config.MYSQL_PORT == 3307
            assert config.MYSQL_DATABASE == "exam_db"
            assert DBUtil.PORT == config.MYSQL_PORT

        with allure.step("使用该配置查询数据库"):
            row = DBUtil.query_one("SELECT COUNT(*) c FROM user")
            assert row["c"] >= 3
