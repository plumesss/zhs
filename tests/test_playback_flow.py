import unittest
from unittest.mock import Mock, patch

import monitor
from exam import next_item_is_test
from player import _click_sidebar_after_active, switch_next_chapter


class StopMonitoring(Exception):
    pass


class PlaybackFlowTests(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.context = Mock()

    def test_opens_test_at_threshold_when_test_is_next(self):
        with (
            patch("monitor.time.sleep", side_effect=[None, StopMonitoring]),
            patch("monitor.handle_all_popups", return_value=False),
            patch(
                "monitor.get_video_info",
                return_value={
                    "currentTime": 80,
                    "duration": 100,
                    "ended": False,
                    "paused": False,
                },
            ),
            patch("monitor.next_item_is_test", return_value=True),
            patch("monitor.handle_chapter_test", return_value=True) as handle_test,
            patch("monitor.switch_next_chapter", return_value=True) as switch_next,
            patch("monitor.wait_video_ready"),
            patch("monitor.set_speed"),
            patch("monitor.resume_playback"),
        ):
            with self.assertRaises(StopMonitoring):
                monitor.monitor_and_advance(
                    self.page,
                    self.context,
                    speed=1.5,
                    switch_at_progress=80,
                )

        handle_test.assert_called_once()
        switch_next.assert_called_once_with(self.page, skip_test=True)

    def test_switches_to_video_at_threshold_when_next_item_is_not_test(self):
        with (
            patch("monitor.time.sleep", side_effect=[None, StopMonitoring]),
            patch("monitor.handle_all_popups", return_value=False),
            patch(
                "monitor.get_video_info",
                return_value={
                    "currentTime": 80,
                    "duration": 100,
                    "ended": False,
                    "paused": False,
                },
            ),
            patch("monitor.next_item_is_test", return_value=False),
            patch("monitor.handle_chapter_test") as handle_test,
            patch("monitor.switch_next_chapter", return_value=True) as switch_next,
            patch("monitor.wait_video_ready"),
            patch("monitor.set_speed"),
            patch("monitor.resume_playback"),
        ):
            with self.assertRaises(StopMonitoring):
                monitor.monitor_and_advance(
                    self.page,
                    self.context,
                    speed=1.5,
                    switch_at_progress=80,
                )

        handle_test.assert_not_called()
        switch_next.assert_called_once_with(self.page, skip_test=False)

    def test_switches_to_next_chapter_after_test(self):
        with (
            patch("monitor.time.sleep", side_effect=[None, StopMonitoring]),
            patch("monitor.handle_all_popups", return_value=False),
            patch(
                "monitor.get_video_info",
                return_value={
                    "currentTime": 100,
                    "duration": 100,
                    "ended": True,
                    "paused": True,
                },
            ),
            patch("monitor.next_item_is_test", return_value=True),
            patch("monitor.handle_chapter_test", return_value=True),
            patch("monitor.switch_next_chapter", return_value=True) as switch_next,
            patch("monitor.wait_video_ready"),
            patch("monitor.set_speed"),
            patch("monitor.resume_playback"),
        ):
            with self.assertRaises(StopMonitoring):
                monitor.monitor_and_advance(
                    self.page,
                    self.context,
                    speed=1.5,
                )

        switch_next.assert_called_once_with(self.page, skip_test=True)

    def test_sidebar_switch_passes_skip_test_to_named_callback_argument(self):
        self.page.evaluate.side_effect = [
            {"action": "expand", "selector": "button.chapter-toggle"},
            {"action": "click", "selector": ".chapter-item:nth-of-type(4)"},
        ]
        expand_locator = Mock()
        expand_locator.count.return_value = 1
        lesson_locator = Mock()
        lesson_locator.count.return_value = 1
        self.page.locator.side_effect = [expand_locator, lesson_locator]

        self.assertTrue(_click_sidebar_after_active(self.page, skip_test=True))

        script, skip_test = self.page.evaluate.call_args_list[0].args
        self.assertIn("(skipTest) => {", script)
        self.assertNotIn("arguments[0]", script)
        self.assertTrue(skip_test)
        sibling_scan = script.index("const index = siblings.indexOf(scan);")
        skip_test_guard = script.index("if (isTest(candidate))", sibling_scan)
        nested_candidates = script.index("const nestedCandidates", sibling_scan)
        expand_action = script.index("const expandIcon", sibling_scan)
        self.assertLess(skip_test_guard, expand_action)
        self.assertLess(nested_candidates, expand_action)
        self.assertNotIn(".click()", script)
        expand_locator.click.assert_called_once_with(timeout=3000)
        lesson_locator.click.assert_called_once_with(timeout=3000)
        self.page.wait_for_timeout.assert_called_once_with(800)
        self.assertEqual(self.page.evaluate.call_count, 2)

    def test_test_detection_uses_sidebar_scope_and_deepest_active_item(self):
        self.page.evaluate.return_value = False

        self.assertFalse(next_item_is_test(self.page))

        script = self.page.evaluate.call_args.args[0]
        self.assertIn("let p = firstTestBox.parentElement;", script)
        self.assertIn("'.chapter-item.current'", script)
        self.assertIn(".test-box, .chapter-item,", script)
        self.assertIn(
            "!activeMatches.some((other) => other !== el && el.contains(other))",
            script,
        )
        self.assertIn("const isLeaf = (el) => !el.querySelector(leafSelector);", script)
        self.assertIn("el.textContent", script)
        self.assertNotIn("}).filter(isVisible).filter(hasText);", script)

    def test_does_not_report_existing_video_as_successful_chapter_switch(self):
        with (
            patch("player._video_signature", return_value={"time": 30, "dur": 100}),
            patch("player._click_first_visible", return_value=False),
            patch("player._click_sidebar_after_active", return_value=True) as click_sidebar,
            patch("player._wait_video_change", return_value=False),
            patch("player.log.warning"),
        ):
            self.assertFalse(switch_next_chapter(self.page, skip_test=True))

        click_sidebar.assert_called_once_with(self.page, skip_test=True)
        self.page.wait_for_selector.assert_not_called()


if __name__ == "__main__":
    unittest.main()
