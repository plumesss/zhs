"""Failure paths that used to end the run."""
import threading
import unittest
from unittest.mock import Mock, patch
import exam
import monitor
import player
import runtime
from platform_support import edge_executable, edge_launch_options


class StopMonitoring(Exception):
    pass


class RetryTests(unittest.TestCase):
    def test_unopenable_test_is_handed_to_the_user_after_three_attempts(self):
        ended = dict(currentTime=100, duration=100, ended=True, paused=True, rate=1)
        with (patch('monitor.time.sleep', side_effect=[None] * 3 + [StopMonitoring]),
              patch('monitor.get_video_info', return_value=ended),
              patch('monitor.handle_all_popups', return_value=False),
              patch('monitor.next_item_is_test', return_value=True),
              patch('monitor.handle_chapter_test', return_value=False) as attempt,
              patch('monitor.switch_next_chapter', return_value=True) as switch,
              patch('monitor.wait_video_ready'), patch('monitor.set_speed'), patch('monitor.resume_playback'),
              patch('monitor.runtime.request_user') as ask):
            with self.assertRaises(StopMonitoring):
                monitor.monitor_and_advance(Mock(), Mock(), speed=1)
        self.assertEqual(attempt.call_count, 3)
        ask.assert_called_once()
        switch.assert_called_once()

    def test_tab_closing_after_submit_counts_as_done(self):
        test_page = Mock()
        test_page.is_closed.return_value = True
        test_page.wait_for_timeout.side_effect = [None, Exception('Target closed')]
        with (patch('exam.parse_exam_questions', return_value=[{}]),
              patch('exam.answer_exam_questions', return_value=1), patch('exam._submit_exam', return_value=True)):
            self.assertTrue(exam._complete_exam(test_page, Mock(), None, 'A', True))


@unittest.skipUnless(edge_executable(), 'Local Edge required')
class PlayerButtonTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        browser = self.pw.chromium.launch(**edge_launch_options(), headless=True)
        self.addCleanup(browser.close)
        self.page = browser.new_page()

    def clicks(self):
        return self.page.evaluate('window.clicks')

    def load(self, locked):
        self.page.set_content('''<li id="lesson">1.1 课程介绍</li><li id="number">1</li><video></video>
        <button class="vjs-playback-rate" id="rate">倍速</button><ul><li id="one">1.0x</li></ul><script>
        window.clicks=[];document.addEventListener('click',e=>clicks.push(e.target.id));
        if(%s)Object.defineProperty(document.querySelector('video'),'playbackRate',{get:()=>2,set:()=>{}});
        </script>''' % ('true' if locked else 'false'))

    def test_normal_speed_never_clicks_a_lesson(self):
        self.load(locked=False)
        player.set_speed(self.page, 1.0)
        self.assertEqual(self.clicks(), [])

    def test_speed_menu_fallback_picks_the_exact_option(self):
        self.load(locked=True)
        player.set_speed(self.page, 1.0)
        self.assertEqual(self.clicks(), ['rate', 'one'])

    def test_speed_button_is_not_mistaken_for_play(self):
        self.load(locked=False)
        player.click_play(self.page)
        # 视频没有来源时 play() 永不返回；这里能走到断言就说明没有卡死
        self.assertNotIn('rate', self.clicks())

    def test_resuming_an_unloaded_video_does_not_hang(self):
        self.load(locked=False)
        control = runtime.Controller()
        control.page = self.page
        self.page.evaluate("Object.defineProperty(document.querySelector('video'),'paused',{get:()=>false})")
        control.paused.set()
        threading.Timer(0.3, control.paused.clear).start()
        control.checkpoint()


if __name__ == '__main__':
    unittest.main()
