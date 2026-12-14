"""Thread-local bridge between the CLI player and a desktop controller."""
from contextvars import ContextVar
import threading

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
                self.page.evaluate("document.querySelector('video')?.play().catch(() => {})")
            except Exception:
                pass
        self.notify('running', {})

    def request(self, message, kind='manual'):
        self.checkpoint()
        self.continued.clear()
        self.notify('request', {'message': message, 'kind': kind})
        while not self.continued.wait(0.1):
            self.checkpoint()
            if self.page is not None:
                self.page.wait_for_timeout(50)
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


def request_user(message, kind='manual'):
    if current() is not None:
        current().request(message, kind)
        return ''
    return input(message + '（完成后按回车继续）')
