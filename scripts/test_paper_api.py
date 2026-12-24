"""
M3 试卷组卷管理 - 接口层用例（13 条）：创建参数校验、组卷增删、发布状态流转、查询与删除。
与 test_paper.py 的 2 条 UI 用例共同构成 M3 模块共 15 条用例。
"""
import allure
import pytest

from utils import ApiClient, DBUtil, check, log


@allure.feature("M3 试卷组卷管理")
class TestPaperApi:
    def setup_method(self):
        self.api = ApiClient()
        self.api.reset_data()
        self.api.login("teacher01", "123456")
        self.created = []
        log.info("--- setup: 重置试卷数据 ---")

    def teardown_method(self):
        for pid in self.created:
            DBUtil.execute_sql("DELETE FROM paper_question_rel WHERE paper_id=%s", (pid,))
            DBUtil.execute_sql("DELETE FROM exam_paper WHERE id=%s", (pid,))
        self.api.reset_data()
        log.info("--- teardown: 清理新建试卷 ---")

    def create_paper(self, name="接口测试试卷", duration=60, total=60,
                     start="2026-01-01T00:00", end="2027-12-31T23:59"):
        result = self.api.post("/exam_paper/create", json={
            "paper_name": name, "exam_duration": duration, "total_score": total,
            "start_time": start, "end_time": end})
        check(result["code"] == 0, "前置：创建试卷应成功", context=result)
        pid = result["data"]["paper_id"]
        self.created.append(pid)
        return pid

    # ---------- 创建参数校验（5 条：P003-P007） ----------
    @pytest.mark.parametrize("body,expected_msg", [
        ({"paper_name": "", "exam_duration": 60, "total_score": 60,
          "start_time": "2026-01-01T00:00", "end_time": "2027-12-31T23:59"},
         "试卷名称必填"),
        ({"paper_name": "时长边界", "exam_duration": 0, "total_score": 60,
          "start_time": "2026-01-01T00:00", "end_time": "2027-12-31T23:59"},
         "考试时长必须为 1-180 分钟整数"),
        ({"paper_name": "时长越界", "exam_duration": 181, "total_score": 60,
          "start_time": "2026-01-01T00:00", "end_time": "2027-12-31T23:59"},
         "考试时长必须为 1-180 分钟整数"),
        ({"paper_name": "总分越界", "exam_duration": 60, "total_score": 0,
          "start_time": "2026-01-01T00:00", "end_time": "2027-12-31T23:59"},
         "试卷总分必须为 1-1000"),
        ({"paper_name": "时间倒置", "exam_duration": 60, "total_score": 60,
          "start_time": "2027-01-01T00:00", "end_time": "2026-12-31T23:59"},
         "结束时间必须晚于开始时间"),
    ], ids=["P003_empty_name", "P004_duration_zero", "P005_duration_over",
            "P006_total_zero", "P007_time_reversed"])
    @allure.title("P003-P007 - 创建试卷参数校验：{expected_msg}")
    def test_create_invalid_params(self, body, expected_msg):
        result = self.api.post("/exam_paper/create", json=body)
        check(result["code"] != 0 and expected_msg in result["message"],
              f"应拒绝非法参数：{expected_msg}", context=result)

    # ---------- 组卷增删（4 条：P008-P011） ----------
    @allure.title("P008 - 向试卷添加试题成功并落库")
    def test_add_question_success(self):
        pid = self.create_paper()
        result = self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 1, "score": 20})
        check(result["code"] == 0, "加题应成功", context=result)
        check(DBUtil.exists("paper_question_rel", "paper_id=%s AND question_id=%s", (pid, 1)),
              "加题关系应落库")

    @allure.title("P009 - 同一试题重复加入同一试卷被拒绝")
    def test_duplicate_question_rejected(self):
        pid = self.create_paper()
        self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 1, "score": 20})
        result = self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 1, "score": 20})
        check(result["code"] != 0 and "重复" in result["message"],
              "重复加题应被拒绝", context=result)

    @allure.title("P010 - 加入不存在的试题被拒绝")
    def test_add_nonexistent_question(self):
        pid = self.create_paper()
        result = self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 9999, "score": 20})
        check(result["code"] != 0 and "试题不存在" in result["message"],
              "不存在的试题应被拒绝", context=result)

    @allure.title("P011 - 非正整数分值被拒绝")
    def test_add_invalid_score(self):
        pid = self.create_paper()
        result = self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 2, "score": 0})
        check(result["code"] != 0 and "分值必须为正整数" in result["message"],
              "0 分应被拒绝", context=result)

    # ---------- 发布状态流转（2 条：P012-P013） ----------
    @allure.title("P012 - 未组卷的试卷禁止发布")
    def test_publish_without_questions(self):
        pid = self.create_paper()
        result = self.api.put("/exam_paper/status", json={"paper_id": pid, "status": 1})
        check(result["code"] != 0 and "至少选择 1 题" in result["message"],
              "空试卷发布应被拒绝", context=result)

    @allure.title("P013 - 发布成功后试卷状态与详情一致")
    def test_publish_success_and_detail(self):
        pid = self.create_paper()
        self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 1, "score": 60})
        result = self.api.put("/exam_paper/status", json={"paper_id": pid, "status": 1})
        check(result["code"] == 0, "发布应成功", context=result)
        detail = self.api.get(f"/exam_paper/detail?paper_id={pid}")["data"]
        check(detail["paper"]["status"] == 1 and detail["score_sum"] == 60,
              "发布后状态与总分应正确", context=detail)

    # ---------- 查询与删除（2 条：P014-P015） ----------
    @allure.title("P014 - 试卷列表支持关键字与状态过滤")
    def test_list_filter(self):
        pid = self.create_paper(name="过滤专用试卷ABC")
        listed = self.api.get("/exam_paper/list", params={
            "keyword": "过滤专用试卷ABC", "status": 0})["data"]
        check(listed["total"] == 1 and listed["list"][0]["id"] == pid,
              "关键字与状态过滤应精确命中", context=listed)

    @allure.title("P015 - 已发布试卷禁止删除")
    def test_published_paper_cannot_delete(self):
        pid = self.create_paper()
        self.api.post("/exam_paper/add_question", json={
            "paper_id": pid, "question_id": 3, "score": 60})
        self.api.put("/exam_paper/status", json={"paper_id": pid, "status": 1})
        result = self.api.delete(f"/exam_paper/del?paper_id={pid}")
        check(result["code"] != 0 and "已发布" in result["message"],
              "已发布试卷应禁止删除", context=result)
