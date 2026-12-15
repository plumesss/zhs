import importlib
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

import exam
import monitor
import player
import quiz


class StopMonitoring(Exception):
    pass


def video(cur, dur=100, ended=False, paused=False, **extra):
    return {"currentTime": cur, "duration": dur, "ended": ended, "paused": paused, **extra}


class AnswerBankTests(unittest.TestCase):
    def test_imports_without_python_docx(self):
        sys.modules.pop("answer_bank", None)
        with patch.dict(sys.modules, {"docx": None}):
            importlib.import_module("answer_bank")

    def test_does_not_match_a_different_question(self):
        import answer_bank

        bank = [{
            "chapter": "第一章", "number": 1, "type": "单选题",
            "question": "abcdefghij",
            "options": [{"letter": "A", "text": "x"}],
            "answer": ["A"], "answer_texts": ["x"],
        }]
        with patch("answer_bank.load_bank", return_value=bank):
            # 相似度 0.6：是另一道题，不能套用答案
            self.assertIsNone(answer_bank.find_answer("abcdefxxxx", [{"letter": "A", "text": "x"}]))
            self.assertEqual(answer_bank.find_answer("abcdefghij", [{"letter": "B", "text": "x"}]), ["B"])


class ExamTests(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.context = Mock()
        self.exam_page = Mock()
        self.exam_page.url = "https://studentexam.example/stuExamWeb"
        self.exam_page.is_closed.return_value = False
        self.questions = [{"type": "单选题", "question": "q", "options": []}] * 2

    def run_test(self, answered, submitted=True, parsed=None, api=True):
        parsed = self.questions if parsed is None else parsed
        with (
            patch("exam.enter_test", return_value=self.exam_page),
            patch("exam.is_exam_page", return_value=True),
            patch("exam._wait_first_load"),
            patch("exam._capture_api_questions", return_value=self.questions if api else None),
            patch("exam.parse_exam_questions", return_value=parsed),
            patch("exam.answer_exam_questions", return_value=answered),
            patch("exam._submit_exam", return_value=submitted) as submit,
            patch("builtins.input") as ask,
        ):
            result = exam.handle_chapter_test(self.page, self.context)
        return result, submit, ask

    def test_strip_html_decodes_entities(self):
        self.assertEqual(exam._strip_html("<p>&ldquo;a&rdquo;&mdash;b&nbsp;c</p>"), "“a”—b c")

    def test_complete_exam_is_submitted_without_asking(self):
        result, submit, ask = self.run_test(answered=2)
        self.assertTrue(result)
        submit.assert_called_once()
        ask.assert_not_called()

    def test_incomplete_exam_is_not_submitted(self):
        result, submit, ask = self.run_test(answered=1)
        self.assertTrue(result)
        submit.assert_not_called()
        ask.assert_called_once()

    def test_waits_for_manual_submit_when_submit_button_missing(self):
        result, submit, ask = self.run_test(answered=2, submitted=False)
        self.assertTrue(result)
        ask.assert_called_once()

    def test_unrendered_exam_is_not_treated_as_done(self):
        result, submit, ask = self.run_test(answered=0, parsed=[])
        self.assertFalse(result)
        self.exam_page.close.assert_called_once()

    def test_exam_without_questions_is_treated_as_done(self):
        result, submit, ask = self.run_test(answered=0, parsed=[], api=False)
        self.assertTrue(result)

    def test_api_capture_waits_for_slow_response(self):
        page = MagicMock()
        handlers = {}
        page.on.side_effect = lambda event, fn: handlers.setdefault(event, fn)
        response = Mock(url="https://x/doHomework", status=200)
        response.json.return_value = {"rt": {"examBase": {"workExamParts": [{"questionDtos": [{
            "questionType": {"name": "单选题"}, "name": "题干",
            "questionOptions": [{"id": 1, "content": "甲"}],
        }]}]}}}
        waits = []

        def wait(ms):
            waits.append(ms)
            if sum(waits) >= 6000:  # 接口 6 秒后才返回
                handlers["response"](response)

        page.wait_for_timeout.side_effect = wait
        result = exam._capture_api_questions(page)
        self.assertEqual([q["question"] for q in result or []], ["题干"])


class PlayerTests(unittest.TestCase):
    def test_click_play_does_not_toggle_a_playing_video(self):
        page = MagicMock()
        page.evaluate.return_value = True  # 视频正在播放
        player.click_play(page)
        page.locator.assert_not_called()

    def test_enter_course_tolerates_network_idle_timeout(self):
        page = MagicMock()
        page.url = "https://onlineweb.zhihuishu.com/onlinestuh5"
        page.wait_for_load_state.side_effect = Exception("Timeout 15000ms exceeded")
        found = page.locator.return_value
        found.count.return_value = 1
        found.nth.return_value.inner_text.return_value = "运动安全与健康"
        # 页面一直有网络请求时，按“已跳转且出现播放器”判断，不等网络空闲
        found.nth.return_value.locator.return_value.click.side_effect = (
            lambda: setattr(page, "url", "https://studyvideoh5.zhihuishu.com/"))
        with patch("player.log.error"):
            self.assertTrue(player.enter_course(page, "运动安全"))
        found.nth.return_value.locator.return_value.click.assert_called_once()


class QuizTests(unittest.TestCase):
    def test_manual_mode_waits_until_quiz_is_closed(self):
        page = Mock()
        with (
            patch("quiz.detect_quiz", return_value=True),
            patch("quiz._find_quiz", side_effect=[object(), None]) as find_quiz,
            patch("quiz.detect_notification", return_value=False),
        ):
            self.assertTrue(quiz.handle_all_popups(page, auto_answer=False))
        self.assertEqual(find_quiz.call_count, 2)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.page.is_closed.return_value = False
        self.context = Mock()

    def run_monitor(self, infos, sleeps=1, **patches):
        defaults = {
            "handle_all_popups": Mock(return_value=False),
            "next_item_is_test": Mock(return_value=False),
            "handle_chapter_test": Mock(return_value=True),
            "switch_next_chapter": Mock(return_value=True),
            "wait_video_ready": Mock(),
            "set_speed": Mock(),
            "resume_playback": Mock(),
            "click_play": Mock(),
        }
        defaults.update(patches)
        with (
            patch("monitor.time.sleep", side_effect=[None] * sleeps + [StopMonitoring]),
            patch("monitor.get_video_info", side_effect=infos),
            patch.multiple("monitor", **defaults),
        ):
            monitor.monitor_and_advance(self.page, self.context, speed=1.5, switch_at_progress=100)
        return defaults

    def test_starts_a_video_paused_at_zero(self):
        mocks = {"click_play": Mock()}
        with self.assertRaises(StopMonitoring):
            self.run_monitor([video(0, paused=True)], **mocks)
        mocks["click_play"].assert_called_once_with(self.page)

    def test_keeps_running_when_video_info_fails_once(self):
        with self.assertRaises(StopMonitoring):
            self.run_monitor([Exception("Execution context was destroyed"), video(10)], sleeps=2)

    def test_reapplies_speed_when_player_resets_it(self):
        mocks = {"set_speed": Mock()}
        with self.assertRaises(StopMonitoring):
            self.run_monitor([video(10, rate=1.0)], **mocks)
        mocks["set_speed"].assert_called_once_with(self.page, 1.5)

    def test_does_not_switch_before_the_video_ends(self):
        mocks = {"switch_next_chapter": Mock(return_value=True)}
        with self.assertRaises(StopMonitoring):
            self.run_monitor([video(85)], **mocks)
        mocks["switch_next_chapter"].assert_not_called()

    def test_stops_when_no_next_lesson_after_last_video(self):
        mocks = {"switch_next_chapter": Mock(return_value=False)}
        self.run_monitor([video(100, ended=True, paused=True)] * 30, sleeps=30, **mocks)


if __name__ == "__main__":
    unittest.main()
