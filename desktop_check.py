"""Packaged-app checks with a real Edge course fixture, never a platform login."""
import json
from pathlib import Path
import sys
import time
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication
import runtime


def run_check(output):
    from desktop import MainWindow, PlayerWorker
    from playback_session import choose_start
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    evidence = {'packaged': bool(getattr(sys, 'frozen', False)),
                'source': 'local course fixture; no real course', 'platform': sys.platform,
                'closed_browsers': 0, 'selected_lessons': [],
                'video_paused': False, 'video_resumed': False}

    def browser_fixture(settings):
        import browser as edge
        from playwright.sync_api import sync_playwright
        from answer_bank import load_bank
        evidence['bank_questions'] = len(load_bank())
        with sync_playwright() as pw:
            edge.edge_profile = lambda: output / 'edge-profile'  # 不碰用户真实的登录状态
            settings.HEADLESS = True
            browser, _, page = edge.launch_browser(pw, settings)
            try:
                page.set_content((Path(__file__).resolve().parent / 'assets/course_fixture.html').read_text(encoding='utf-8'))
                page.wait_for_function("document.querySelector('video').readyState>=2")
                control = runtime.current()
                control.page = page
                notify = control.notify
                def observe(kind, data):
                    if kind == 'paused':
                        evidence['video_paused'] = page.evaluate("document.querySelector('video').paused")
                    elif kind == 'running' and evidence['video_paused']:
                        evidence['video_resumed'] |= page.evaluate("!document.querySelector('video').paused")
                    notify(kind, data)
                control.notify = observe
                runtime.request_user('本地连接检查，无需登录真实课程。', 'login')
                session = choose_start(page, settings)
                evidence['selected_lessons'].append(session.current['key'])
                evidence['selected_mode'] = session.mode
                evidence['actual_video_matches'] = page.evaluate('window.videoLesson') == 'v2'
                if settings.RESUME_LAST:
                    evidence['resume_requested'] = settings.RESUME_RECORD['key'] == session.current['key']
                page.evaluate("document.querySelector('video').play()")
                while True:
                    runtime.checkpoint()
                    runtime.notify('progress', current=25,duration=100,episode=1,paused=False)
                    page.wait_for_timeout(50)
            finally:
                closed_at = time.monotonic()
                edge.close_browser(browser)
                evidence['browser_close_seconds'] = round(time.monotonic() - closed_at, 2)
                evidence['closed_browsers'] += int(not browser.is_connected())

    settings = QSettings(str(output / 'self-check.ini'), QSettings.Format.IniFormat)
    settings.clear()
    factory = lambda settings: PlayerWorker(settings, browser_fixture)
    window = MainWindow(settings, factory, output / 'zhike.log')
    window.course.setText('本地课程检查')
    window.show()
    stage = ['idle']
    request_id = ['']
    failure = ['']
    started = time.monotonic()
    timer = QTimer()

    def finish(ok, error=''):
        timer.stop()
        evidence.update(ok=ok, error=error, elapsed_seconds=round(time.monotonic() - started, 2))
        (output / 'packaged-check.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
        window.close()
        app.exit(0 if ok else 1)

    def advance():
        nonlocal window
        if stage[0] == 'timeout_stopping':
            if window.worker is None:
                finish(False, failure[0])
            return
        if time.monotonic() - started > 110:
            if window.worker is not None:
                failure[0] = 'Timed out at ' + stage[0] + ': ' + window.logs.toPlainText()
                window.stop_run()
                stage[0] = 'timeout_stopping'
            else:
                finish(False, 'Timed out at ' + stage[0] + ': ' + window.logs.toPlainText())
            return
        if stage[0] == 'idle':
            evidence['ui_characters_renderable'] = all(window.course.fontMetrics().inFontUcs4(ord(c)) for c in '知课学习Windows0123')
            window.start_button.click()
            stage[0] = 'login'
        elif stage[0] in ('login','resume_login') and window.state == 'request':
            evidence['login_button'] = window.continue_button.isVisible()
            evidence['duplicate_start_blocked'] = not window.start_button.isEnabled()
            window.continue_button.click()
            stage[0] = 'picker' if stage[0] == 'login' else 'resume_picker'
        elif stage[0] == 'picker' and window.catalog_dialog:
            dialog=window.catalog_dialog
            evidence['catalog_count'] = len(dialog.data['items'])
            request_id[0]=dialog.data['request_id']
            dialog.refresh_button.click()
            stage[0]='refreshed_picker'
        elif stage[0] == 'refreshed_picker' and window.catalog_dialog and window.catalog_dialog.data['request_id'] != request_id[0]:
            dialog=window.catalog_dialog
            evidence['refresh_reloaded'] = True
            dialog.tree.setCurrentItem(dialog.tree.topLevelItem(0).child(1))
            dialog.mode.setCurrentIndex(1)
            evidence['single_preview'] = '仅播放' in dialog.preview.text()
            dialog.grab().save(str(output / 'catalog-preview.png'))
            dialog.play_button.click()
            stage[0] = 'running'
        elif stage[0] == 'running' and window.state == 'running' and window.progress.value() == 250:
            evidence['saved_lesson'] = bool(window.read_bookmark() and window.read_bookmark()['key'] == 'id:v2')
            window.grab().save(str(output / 'packaged-preview.png'))
            window.pause_button.click()
            stage[0] = 'paused'
        elif stage[0] == 'paused' and window.state == 'paused':
            window.pause_button.click()
            stage[0] = 'resumed'
        elif stage[0] == 'resumed' and window.state == 'running':
            window.stop_button.click()
            stage[0] = 'stopping'
        elif stage[0] == 'stopping' and window.worker is None:
            evidence['controls_restored'] = window.start_button.isEnabled()
            window.course.setText('另一门课')
            evidence['per_course'] = not window.resume_button.isEnabled()
            window.close()
            window = MainWindow(QSettings(str(output / 'self-check.ini'), QSettings.Format.IniFormat), factory, output / 'zhike.log')
            window.show()
            evidence['restored_on_restart'] = window.read_bookmark()['key'] == 'id:v2'
            window.resume_button.click()
            stage[0]='resume_login'
        elif stage[0] == 'resume_picker' and window.catalog_dialog:
            dialog=window.catalog_dialog
            evidence['resume_validated'] = bool(dialog.data['previous'] and dialog.selected()['key'] == 'id:v2')
            dialog.grab().save(str(output / 'resume-preview.png'))
            dialog.play_button.click()
            stage[0]='resume_running'
        elif stage[0] == 'resume_running' and window.state == 'running':
            window.stop_button.click()
            stage[0]='resume_stopping'
        elif stage[0] == 'resume_stopping' and window.worker is None:
            checks = ['ui_characters_renderable', 'video_paused', 'video_resumed', 'login_button',
                      'duplicate_start_blocked', 'controls_restored', 'actual_video_matches',
                      'refresh_reloaded', 'single_preview', 'saved_lesson', 'per_course',
                      'restored_on_restart', 'resume_validated', 'resume_requested']
            ok = all(evidence.get(key) for key in checks) and evidence.get('bank_questions') == 90 and evidence['closed_browsers'] == 2 and evidence['selected_lessons'] == ['id:v2','id:v2']
            finish(ok, '' if ok else window.logs.toPlainText())
        elif stage[0] != 'idle' and window.worker is None:
            finish(False, 'Worker exited at ' + stage[0] + ': ' + window.logs.toPlainText())

    timer.timeout.connect(advance)
    timer.start(100)
    return app.exec()
