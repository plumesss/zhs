"""Packaged-app self-check using a local video fixture, without platform login."""
import json
from pathlib import Path
import sys
import time
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication
import runtime
from platform_support import edge_executable, edge_launch_options


def run_check(output):
    from desktop import MainWindow, PlayerWorker
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    evidence = {'packaged': bool(getattr(sys, 'frozen', False)), 'source': 'local fixture; no real course', 'platform': sys.platform,
                'browser_closed': False, 'video_paused': False, 'video_resumed': False}

    def browser_fixture(settings):
        from playwright.sync_api import sync_playwright
        from answer_bank import load_bank
        evidence['bank_questions'] = len(load_bank())
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**edge_launch_options(), headless=True)
            try:
                page = browser.new_page()
                page.set_content('''<canvas width="320" height="180"></canvas><video muted autoplay></video>
                <script>const canvas=document.querySelector('canvas');let frame=0;
                setInterval(()=>{const c=canvas.getContext('2d');c.fillStyle=++frame%2?'green':'white';
                c.fillRect(0,0,320,180)},50);document.querySelector('video').srcObject=canvas.captureStream(10);</script>''')
                page.wait_for_function("!document.querySelector('video').paused")
                control = runtime.current()
                control.page = page
                notify = control.notify
                def observe(kind, data):
                    if kind == 'paused':
                        evidence['video_paused'] = page.evaluate("document.querySelector('video').paused")
                    elif kind == 'running' and evidence['video_paused']:
                        evidence['video_resumed'] = page.evaluate("!document.querySelector('video').paused")
                    notify(kind, data)
                control.notify = observe
                runtime.request_user('本地连接检查，无需登录真实课程。', 'login')
                while True:
                    runtime.checkpoint()
                    page.wait_for_timeout(50)
            finally:
                closed_at = time.monotonic()
                browser.close()
                evidence['browser_close_seconds'] = round(time.monotonic() - closed_at, 2)
                evidence['browser_closed'] = not browser.is_connected()

    settings = QSettings(str(output / 'self-check.ini'), QSettings.Format.IniFormat)
    window = MainWindow(settings, lambda settings: PlayerWorker(settings, browser_fixture))
    window.show()
    stage = ['idle']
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
        if stage[0] == 'timeout_stopping':
            if window.worker is None:
                finish(False, failure[0])
            return
        if time.monotonic() - started > 50:
            if window.worker is not None:
                failure[0] = 'Timed out: ' + window.logs.toPlainText()
                window.stop_run()
                stage[0] = 'timeout_stopping'
            else:
                finish(False, 'Timed out: ' + window.logs.toPlainText())
            return
        if stage[0] == 'idle':
            evidence['ui_characters_renderable'] = all(window.course.fontMetrics().inFontUcs4(ord(c)) for c in '知课学习Windows0123')
            window.grab().save(str(output / 'packaged-preview.png'))
            window.start_button.click()
            stage[0] = 'login'
        elif stage[0] == 'login' and window.state == 'request':
            evidence['login_button'] = window.continue_button.isVisible()
            evidence['duplicate_start_blocked'] = not window.start_button.isEnabled()
            window.continue_button.click()
            stage[0] = 'running'
        elif stage[0] == 'running' and window.state == 'running':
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
            checks = ['ui_characters_renderable', 'browser_closed', 'video_paused', 'video_resumed', 'login_button',
                      'duplicate_start_blocked', 'controls_restored']
            ok = all(evidence.get(key) for key in checks) and evidence.get('bank_questions') == 90
            finish(ok, '' if ok else window.logs.toPlainText())
        elif stage[0] != 'idle' and window.worker is None:
            finish(False, window.logs.toPlainText())

    timer.timeout.connect(advance)
    timer.start(100)
    return app.exec()
