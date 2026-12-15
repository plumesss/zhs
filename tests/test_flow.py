"""Whole runs against a local mock site in real Edge: connect, play, take the chapter test, finish."""
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import config
import runtime
from auto_play import main
from platform_support import edge_executable
from mock_site import MockSite

BANK = [dict(chapter='一', number=1, type='单选题', question='模拟题',
             options=[dict(letter='A', text='甲')], answer=['A'], answer_texts=['甲'])]


@unittest.skipUnless(edge_executable(), 'Local Edge required')
class FlowTests(unittest.TestCase):
    def play(self, query='', exam_done=False, bank=BANK, on_manual=None, mode='continuous'):
        site = MockSite(exam_done=exam_done)
        self.addCleanup(site.close)
        # Edge helper processes may still be writing to the profile for a moment after exit.
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        asked = []
        self.unfinished = []

        def notify(kind, data):
            if kind == 'request' and data['kind'] != 'login':
                asked.append(data['message'])
                if on_manual:
                    on_manual(control)
                else:
                    control.continued.set()
            elif kind == 'catalog':
                control.catalog_commands.put(dict(request_id=data['request_id'], action='select',
                                                  key='id:v1' if mode == 'continuous' else 'id:v2', mode=mode))
            elif kind == 'unfinished':
                self.unfinished.append(data['title'])
        control = runtime.Controller(notify)
        token = runtime.bind(control)
        timer = threading.Timer(120, control.stop)
        timer.start()
        settings = {key: getattr(config, key) for key in dir(config) if key.isupper()}
        settings.update(COURSE_NAME='本地课程', LOGIN_URL=site.url + '?len=2&' + query, SPEED=1.0,
                        HEADLESS=True, SELECT_START=True)
        try:
            with (patch('playback_session.MARK_WAIT', 2), patch('browser.edge_profile', return_value=Path(folder.name)),
                  patch('answer_bank.load_bank', return_value=bank)):
                main(SimpleNamespace(**settings))  # 登录确认由课程列表自动完成
        finally:
            timer.cancel()
            runtime.unbind(token)
        return site, asked

    def assert_finished(self, site):
        visited = list(dict.fromkeys(site.opened()))
        self.assertEqual(visited, ['v1', 'v2', 'v3', 'v4'])
        # 没有因为倍速菜单或标记错位而跳回前面的小节
        self.assertEqual(site.opened(), sorted(site.opened()))

    def test_test_entry_taking_the_current_marker_does_not_interrupt(self):
        site, asked = self.play('marker=1')
        self.assert_finished(site)
        self.assertEqual(site.events.count(('submit', '1')), 1)
        self.assertEqual(asked, [])

    def test_course_page_refreshing_after_the_test(self):
        site, _ = self.play('marker=1&reload=1&slow=1500')
        self.assert_finished(site)

    def test_test_opening_in_the_same_tab(self):
        site, _ = self.play('same=1')
        self.assert_finished(site)
        self.assertEqual(site.events.count(('submit', '1')), 1)

    def test_finished_test_is_skipped(self):
        site, asked = self.play('marker=1', exam_done=True)
        self.assert_finished(site)
        self.assertEqual(asked, [])

    def test_user_closing_the_test_tab_continues_automatically(self):
        site, asked = self.play(bank=[], on_manual=lambda control: control.page.context.pages[-1].close())
        self.assert_finished(site)
        self.assertEqual(len(asked), 1)

    def test_lesson_without_completion_mark_is_played_again(self):
        site, asked = self.play('short=2')
        self.assertEqual(list(dict.fromkeys(site.opened())), ['v1', 'v2', 'v3', 'v4'])
        self.assertEqual(site.plays(), {'v1': 1, 'v2': 2, 'v3': 1, 'v4': 1})
        self.assertEqual((asked, self.unfinished), ([], []))

    def test_platform_moving_on_by_itself_does_not_skip_the_check(self):
        site, _ = self.play('short=2&autonext=1')
        self.assertEqual(site.plays()['v2'], 2)
        self.assertEqual(site.opened()[-1], 'v4')
        self.assertEqual(self.unfinished, [])

    def test_marks_that_need_a_refresh_do_not_cause_replays(self):
        site, _ = self.play('short=1&stale=1')
        self.assertEqual(site.plays(), {'v1': 1, 'v2': 1, 'v3': 1, 'v4': 1})
        self.assertEqual(self.unfinished, [])

    def test_notice_covering_the_directory_after_a_refresh(self):
        site, asked = self.play('short=2&popup=1', mode='single')
        self.assertEqual(site.plays().get('v2'), 2)
        self.assertNotIn('v3', site.opened())
        self.assertEqual(asked, [])

    def test_lesson_that_never_completes_is_reported_not_repeated_forever(self):
        site, _ = self.play('short=99')
        self.assertEqual(site.plays(), {'v1': 1, 'v2': 3, 'v3': 1, 'v4': 1})
        self.assertEqual(self.unfinished, ['1.2 学习方法'])

    def test_single_lesson_is_also_replayed_until_complete(self):
        site, _ = self.play('short=2', mode='single')
        self.assertEqual(site.plays().get('v2'), 2)
        self.assertNotIn('v3', site.opened())

    def test_opening_another_course_asks_the_user(self):
        site, asked = self.play('name=另一门课')
        self.assertEqual(len(asked), 1)
        self.assertIn('另一门课', asked[0])
        self.assertIn('本地课程', asked[0])
        self.assert_finished(site)  # 用户点继续即表示就用这门课


if __name__ == '__main__':
    unittest.main()
