"""在线考试答题页 Page Object。"""
import allure
from base import BasePage
import config


class ExamPage(BasePage):
    def open(self):
        super().open(f"{config.BASE_URL}/exam.html")
        return self

    def get_available_papers(self):
        self.open()
        return self.find_elements_when(
            "css selector", '[data-testid^="exam-paper-row-"]')

    @allure.step("UI 进入考试: 试卷{paper_id}")
    def start_exam(self, paper_id):
        self.open()
        self.click(*self.testid(f"start-exam-{paper_id}"))

    @allure.step("UI 作答: 题{question_id} 选项{option_index}")
    def answer_question(self, question_id, option_index):
        self.click(*self.testid(f"answer-{question_id}-{option_index}"))

    def get_timer(self):
        return self.get_text(*self.testid("timer"))

    def set_timer_text(self, text):
        """篡改前端倒计时显示（用于缺陷验证，不影响服务端）。"""
        self.execute_script(
            "document.querySelector('[data-testid=timer]').textContent = arguments[0];", text
        )

    @allure.step("UI 提交试卷")
    def submit_exam(self):
        self.click(*self.testid("submit-exam-btn"))
        # 等待异步提交 /exam/submit 完成并渲染结果，避免读取 DOM 竞态
        self.wait_visible(*self.testid("final-score"), timeout=10)

    def get_final_score(self):
        return int(self.get_text(*self.testid("final-score")))

    def get_message(self):
        return self.get_text(*self.testid("page-msg"))

    def is_result_visible(self):
        return self.is_exists(*self.testid("result-panel"))
