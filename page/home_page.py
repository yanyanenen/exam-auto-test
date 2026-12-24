"""首页 Page Object。"""
from base import BasePage


class HomePage(BasePage):
    def get_current_user(self):
        return self.get_text(*self.testid("current-user"))

    def get_current_role(self):
        return self.get_text(*self.testid("current-role"))

    def goto_questions(self):
        self.click(*self.testid("nav-questions"))

    def goto_papers(self):
        self.click(*self.testid("nav-papers"))

    def goto_exam(self):
        self.click(*self.testid("nav-exam"))

    def goto_scores(self):
        self.click(*self.testid("nav-scores"))

    def logout(self):
        self.click(*self.testid("logout-btn"))
