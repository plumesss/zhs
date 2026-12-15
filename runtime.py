"""Thread-local bridge between the CLI player and a desktop controller."""
from contextvars import ContextVar
import threading
import queue
import uuid

_current = ContextVar('zhs_controller', default=None)


class RunStopped(BaseException):
    """Cooperative cancellation; broad site-error handlers must not swallow it."""


class Controller:
    def __init__(self, notify=lambda kind, data: None):
        self.notify = notify
        self.stopped = threading.Event()
        self.paused = threading.Event()
        self.continued = threading.Event()
        self.page = None
        self.catalog_commands = queue.Queue()

    def stop(self):
        self.stopped.set()
        self.continued.set()

    def checkpoint(self):
        if self.stopped.is_set():
            raise RunStopped()
        if not self.paused.is_set():
            return
        was_playing = False
        if self.page is not None:
            try:
                was_playing = self.page.evaluate(
                    "() => { const v=document.querySelector('video'); "
                    "if (!v) return false; const playing=!v.paused; v.pause(); return playing; }"
                )
            except Exception:
                pass
        self.notify('paused', {})
        while self.paused.is_set():
            if self.stopped.wait(0.1):
                raise RunStopped()
            if self.page is not None:
                try:
                    self.page.wait_for_timeout(50)
                except Exception:
                    pass
        self.checkpoint()
        if was_playing:
            try:
                self.page.evaluate("() => { document.querySelector('video')?.play()?.catch(() => {}); }")
            except Exception:
                pass
        self.notify('running', {})

    def choose_catalog(self, items, previous=None, error=''):
        request_id = uuid.uuid4().hex
        self.notify('catalog', {'items': items, 'previous': previous,
                               'error': error, 'request_id': request_id})
        while True:
            self.checkpoint()
            if self.page is not None:
                self.page.evaluate("document.querySelector('video')?.pause()")
                self.page.wait_for_timeout(50)
            try:
                command = self.catalog_commands.get(timeout=0.1)
            except queue.Empty:
                continue
            if command.get('request_id') == request_id:
                return command

    def request(self, message, kind='manual', done=None):
        """等用户点继续；done() 返回真时自动继续"""
        self.checkpoint()
        self.continued.clear()
        self.notify('request', {'message': message, 'kind': kind})
        while not self.continued.wait(0.1):
            self.checkpoint()
            if self.page is not None:
                self.page.wait_for_timeout(50)
            try:
                if done is not None and done():
                    break
            except Exception:
                pass  # 页面正在跳转
        self.checkpoint()
        self.notify('running', {})


def current():
    return _current.get()


def bind(controller):
    return _current.set(controller)


def unbind(token):
    _current.reset(token)


def checkpoint():
    if current() is not None:
        current().checkpoint()


def notify(kind, **data):
    if current() is not None:
        current().notify(kind, data)


def request_user(message, kind='manual', done=None):
    if current() is not None:
        current().request(message, kind, done)
        return ''
    return input(message + '（完成后按回车继续）')
