"""Desktop integration checks. Requires optional desktop dependencies and local Edge."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import threading
import time
import unittest

try:
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    raise unittest.SkipTest('Install requirements-desktop.txt for desktop tests')

from desktop import MainWindow, PlayerWorker
import runtime
from platform_support import edge_executable, edge_launch_options


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = QSettings(str(Path(self.temp.name) / 'test.ini'), QSettings.Format.IniFormat)
        self.log_file = Path(self.temp.name) / 'logs' / 'zhike.log'
        self.window = MainWindow(self.settings, log_file=self.log_file)
        self.window.show()
        QTest.qWait(60)

    def tearDown(self):
        if self.window.worker:
            self.window.stop_run()
            self.wait_for(lambda: self.window.worker is None, 35000)
        self.window.close()
        self.app.processEvents()
        self.temp.cleanup()

    def wait_for(self, predicate, timeout=6000):
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            # QTest.qWait holds the Python GIL here and starves lazy imports on QThread.
            time.sleep(0.025)
        self.fail('Timed out waiting for desktop state: ' + self.window.state)

    def click(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

    def test_idle_layout_and_empty_course_validation(self):
        self.assertTrue(all(self.window.course.fontMetrics().inFontUcs4(ord(c)) for c in '知课学习Windows0123'))
        self.assertFalse(self.window.pause_button.isEnabled())
        self.assertFalse(self.window.stop_button.isEnabled())
        self.assertTrue(self.window.continue_button.isHidden())
        output = Path(__file__).resolve().parents[2] / 'artifacts' / 'mac-qa'
        output.mkdir(parents=True, exist_ok=True)
        self.assertTrue(self.window.grab().save(str(output / 'desktop-preview.png')))
        self.window.course.clear()
        self.click(self.window.start_button)
        self.assertIsNone(self.window.worker)
        self.assertIn('填写课程', self.window.status_title.text())

    def test_worker_failure_restores_controls(self):
        def failing(settings):
            raise RuntimeError('测试连接失败，请重试')
        self.window.worker_factory = lambda settings: PlayerWorker(settings, failing)
        self.click(self.window.start_button)
        self.wait_for(lambda: self.window.worker is None)
        self.assertTrue(self.window.start_button.isEnabled())
        self.assertIn('需要检查', self.window.badge.text())
        self.assertIn('测试连接失败', self.window.description.text())
        self.assertFalse(self.window.pause_button.isEnabled())

    def test_run_record_is_saved_without_exporting(self):
        import logging
        def running(settings):
            logging.getLogger('zhihuishu').info('[视频] 测试记录')
            runtime.notify('notice', message='测试提醒')
            raise RuntimeError('测试中断')
        self.window.worker_factory = lambda settings: PlayerWorker(settings, running)
        self.window.course.setText('课程甲')
        self.click(self.window.start_button)
        self.wait_for(lambda: self.window.worker is None)
        saved = self.log_file.read_text(encoding='utf-8')
        for text in ('开始新一轮：课程甲', '[视频] 测试记录', '测试提醒', '测试中断'):
            self.assertIn(text, saved)
        self.assertRegex(saved, r'(?m)^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ')

    def test_unwritable_log_location_does_not_stop_the_app(self):
        blocked = Path(self.temp.name) / 'file'
        blocked.write_text('x')
        window = MainWindow(self.settings, log_file=blocked / 'zhike.log')
        window.write_log('仍然显示')
        self.assertIn('仍然显示', window.logs.toPlainText())
        window.close()

    def test_unfinished_lessons_are_listed_when_the_run_ends(self):
        self.window.worker_factory = lambda settings: PlayerWorker(
            settings, lambda settings: runtime.notify('unfinished', title='1.2 学习方法'))
        self.click(self.window.start_button)
        self.wait_for(lambda: self.window.worker is None)
        self.assertIn('1.2 学习方法', self.window.description.text())

    def test_stopping_cancels_before_exam_answers_are_clicked(self):
        from unittest.mock import Mock, patch
        from exam import answer_exam_questions
        control = runtime.Controller()
        control.stop()
        token = runtime.bind(control)
        try:
            with patch('exam._select_answer') as select:
                with self.assertRaises(runtime.RunStopped):
                    answer_exam_questions(Mock(), [{'type': '单选题'}])
                select.assert_not_called()
        finally:
            runtime.unbind(token)

    def test_close_while_waiting_for_login_stops_worker(self):
        completed = threading.Event()
        def waiting(settings):
            try:
                runtime.request_user('本地测试：等待登录', 'login')
            finally:
                completed.set()
        self.window.worker_factory = lambda settings: PlayerWorker(settings, waiting)
        self.click(self.window.start_button)
        self.wait_for(lambda: self.window.state == 'request')
        self.assertFalse(self.window.continue_button.isHidden())
        self.window.close()
        self.wait_for(lambda: self.window.worker is None)
        self.assertTrue(completed.is_set())
        self.assertFalse(self.window.isVisible())

    @unittest.skipUnless(edge_executable(), 'Local Edge required')
    def test_real_edge_login_confirmation_pause_resume_stop(self):
        evidence = {'closed': False, 'paused': False, 'resumed': False}
        main_thread = threading.get_ident()

        def local_browser(settings):
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(**edge_launch_options(), headless=True)
                try:
                    page = browser.new_page()
                    evidence['worker_thread'] = threading.get_ident()
                    page.set_content('''<canvas id="c" width="320" height="180"></canvas>
                    <video muted autoplay></video><script>
                    const canvas=document.querySelector('canvas');
                    let frame=0;
                    setInterval(() => {const ctx=canvas.getContext('2d');
                    ctx.fillStyle=++frame%2?'green':'white';ctx.fillRect(0,0,320,180)}, 50);
                    document.querySelector('video').srcObject=canvas.captureStream(10);
                    </script>''')
                    page.wait_for_function("!document.querySelector('video').paused")
                    control = runtime.current()
                    control.page = page
                    notify = control.notify
                    def observe(kind, data):
                        if kind == 'paused':
                            evidence['paused'] = page.evaluate("document.querySelector('video').paused")
                        if kind == 'running' and evidence['paused']:
                            evidence['resumed'] = page.evaluate("!document.querySelector('video').paused")
                        notify(kind, data)
                    control.notify = observe
                    runtime.request_user('本地测试：确认浏览器连接', 'login')
                    while True:
                        runtime.checkpoint()
                        page.wait_for_timeout(50)
                finally:
                    closed_at = time.monotonic()
                    browser.close()
                    evidence['close_seconds'] = round(time.monotonic() - closed_at, 2)
                    evidence['closed'] = not browser.is_connected()

        self.window.worker_factory = lambda settings: PlayerWorker(settings, local_browser)
        self.window.course.setText('本地浏览器验证')
        self.click(self.window.start_button)
        self.wait_for(lambda: self.window.state == 'request', 20000)
        self.assertFalse(self.window.start_button.isEnabled())
        self.assertFalse(self.window.pause_button.isEnabled())
        self.click(self.window.continue_button)
        self.wait_for(lambda: self.window.state == 'running')
        self.click(self.window.pause_button)
        self.wait_for(lambda: self.window.state == 'paused')
        self.assertTrue(evidence['paused'])
        self.click(self.window.pause_button)
        self.wait_for(lambda: self.window.state == 'running')
        self.assertTrue(evidence['resumed'])
        self.click(self.window.stop_button)
        # Hosted Windows Edge can take about 16 seconds to finish browser.close().
        self.wait_for(lambda: self.window.worker is None, 35000)
        self.assertTrue(evidence['closed'])
        self.assertNotEqual(evidence['worker_thread'], main_thread)
        self.assertIn('已停止', self.window.badge.text())
        self.assertTrue(self.window.start_button.isEnabled())
        self.assertEqual(self.settings.value('course'), '本地浏览器验证')



    def test_bookmarks_survive_restart_and_are_per_course(self):
        self.window.course.setText('课程甲')
        self.assertFalse(self.window.resume_button.isEnabled())
        self.window.on_update('lesson', dict(course_name='课程甲',course_key='course-a',key='video-2',title='学习方法',chapter='第一章'))
        self.assertTrue(self.window.resume_button.isEnabled())
        self.window.course.setText('课程乙')
        self.assertFalse(self.window.resume_button.isEnabled())
        self.window.course.setText('课程甲')
        self.window.close()
        self.window=MainWindow(QSettings(str(Path(self.temp.name) / 'test.ini'), QSettings.Format.IniFormat), log_file=self.log_file)
        self.window.course.setText('课程甲')
        self.assertEqual(self.window.read_bookmark()['key'],'video-2')
        self.assertTrue(self.window.resume_button.isEnabled())
        self.assertIn('学习方法', self.window.resume_label.toolTip())

    def test_picker_search_single_preview_refresh_and_duplicates(self):
        from desktop_catalog import CatalogDialog
        items=[dict(key='1',chapter='第一章',title='介绍',active=True), dict(key='2',chapter='第二章',title='实践',active=False)]
        dialog=CatalogDialog(dict(items=items,previous=None,error='',request_id='request-1'),self.window)
        commands=[];dialog.submitted.connect(commands.append)
        dialog.show();self.app.processEvents()
        self.assertIn('介绍 → 实践',dialog.preview.text())
        dialog.search.setText('实践')
        self.assertFalse(dialog.play_button.isEnabled())
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(1).child(0))
        dialog.mode.setCurrentIndex(1)
        self.assertIn('仅播放', dialog.preview.text())
        self.click(dialog.play_button)
        self.assertEqual(commands,[dict(action='select',key='2',mode='single',request_id='request-1')])
        dialog.close()
        dialog=CatalogDialog(dict(items=[items[0],items[0]],previous=None,error='',request_id='request-2'),self.window)
        self.assertFalse(dialog.play_button.isEnabled())
        dialog.submitted.connect(commands.append)
        self.click(dialog.refresh_button)
        self.assertEqual(commands[-1],dict(action='refresh',request_id='request-2'))
        dialog.close()

    def test_cancelling_picker_stops_worker_and_closes_dialog(self):
        def waiting(settings):
            runtime.current().choose_catalog([dict(key='1',chapter='第一章',title='介绍',active=True)])
        self.window.worker_factory=lambda settings:PlayerWorker(settings,waiting)
        self.click(self.window.start_button)
        self.wait_for(lambda:self.window.catalog_dialog is not None)
        self.assertFalse(self.window.pause_button.isEnabled())
        self.window.catalog_dialog.reject()
        self.wait_for(lambda:self.window.worker is None)
        self.assertIsNone(self.window.catalog_dialog)
        self.assertIn('已停止',self.window.badge.text())


if __name__ == '__main__':
    unittest.main()
