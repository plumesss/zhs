"""Cross-platform desktop client; browser operations stay on one worker thread."""
import json
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from PySide6.QtCore import QSettings, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QVBoxLayout, QWidget,
)
import config
import runtime
from course_catalog import bookmark_slot, normalized
from desktop_catalog import CatalogDialog

from platform_support import VERSION, data_folder, edge_executable
REPOSITORY = 'https://github.com/plumesss/zhs'


def app_icon(size=256):
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('#164C3C'))
    p.drawRoundedRect(8, 8, 240, 240, 58, 58)
    path = QPainterPath()
    path.moveTo(65, 81)
    path.cubicTo(92, 72, 112, 84, 128, 101)
    path.cubicTo(145, 84, 165, 72, 191, 81)
    path.lineTo(191, 173)
    path.cubicTo(164, 166, 143, 176, 128, 192)
    path.cubicTo(112, 176, 91, 166, 65, 173)
    path.closeSubpath()
    p.setBrush(QColor('#E9F5DD'))
    p.drawPath(path)
    p.setPen(QColor('#164C3C'))
    p.drawLine(128, 105, 128, 173)
    p.end()
    return QIcon(pixmap)


class SignalLog(logging.Handler):
    def __init__(self, signal):
        super().__init__()
        self.signal = signal
        self.setFormatter(logging.Formatter('%(asctime)s  %(message)s', '%H:%M:%S'))

    def emit(self, record):
        self.signal.emit(self.format(record))


class PlayerWorker(QThread):
    update = Signal(str, object)
    line = Signal(str)

    def __init__(self, settings, runner=None):
        super().__init__()
        self.settings = settings
        self.runner = runner
        self.control = runtime.Controller(self.update.emit)
        self.outcome = 'stopped'
        self.detail = ''

    def run(self):
        token = runtime.bind(self.control)
        logger = logging.getLogger('zhihuishu')
        logger.setLevel(logging.INFO)
        handler = SignalLog(self.line)
        logger.addHandler(handler)
        try:
            self.update.emit('starting', {})
            if self.runner is None:
                from auto_play import main
                main(self.settings)
            else:
                self.runner(self.settings)
            self.outcome = 'ended'
        except runtime.RunStopped:
            self.outcome = 'stopped'
        except Exception as exc:
            if self.control.stopped.is_set():
                self.outcome = 'stopped'
            else:
                self.outcome = 'error'
                self.detail = str(exc)
                logger.exception('运行中断：%s', exc)
        finally:
            logger.removeHandler(handler)
            runtime.unbind(token)


def label(text, role='', wrap=False):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def card():
    widget = QFrame()
    widget.setObjectName('card')
    return widget


class MainWindow(QMainWindow):
    def __init__(self, preferences=None, worker_factory=PlayerWorker, log_file=None):
        super().__init__()
        self.log_file = Path(log_file or data_folder() / 'Logs' / 'zhike.log')
        self.log_writer = RotatingFileHandler(self.log_file, maxBytes=1_000_000, backupCount=3,
                                              encoding='utf-8', delay=True)
        self.log_writer.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%Y-%m-%d'))
        self.unfinished = []
        self.preferences = preferences or QSettings('ZhsLocal', 'Zhike')
        self.worker_factory = worker_factory
        self.worker = None
        self.state = 'idle'
        self.closing = False
        self.catalog_dialog = None
        self.current_lesson = None
        self.setWindowTitle('知课 · 本地课程助手')
        self.setWindowIcon(app_icon())
        self.resize(460, 600)
        self.setMinimumSize(420, 600)
        self.build_ui()
        self.apply_style()

    def build_ui(self):
        base = QWidget()
        self.setCentralWidget(base)
        outer = QVBoxLayout(base)
        outer.setContentsMargins(20, 16, 20, 14)
        outer.setSpacing(10)

        head = QHBoxLayout()
        head.addWidget(label('知课', 'brand'))
        head.addStretch()
        self.badge = label('●  准备就绪', 'badge')
        head.addWidget(self.badge)
        outer.addLayout(head)

        self.course = QLineEdit(str(self.preferences.value('course', config.COURSE_NAME)))
        self.course.setPlaceholderText('课程名称，与智慧树课程列表一致')
        self.course.setMinimumHeight(38)
        outer.addWidget(self.course)
        options = QHBoxLayout()
        self.speed = QComboBox()
        for value in (1.0, 1.25, 1.5, 2.0):
            self.speed.addItem(f'{value:g} ×', value)
        saved_speed = float(self.preferences.value('speed', config.SPEED))
        self.speed.setCurrentIndex(max(0, self.speed.findData(saved_speed)))
        self.speed.setMinimumHeight(34)
        self.speed.setFixedWidth(92)
        options.addWidget(self.speed)
        options.addSpacing(8)
        self.auto = QCheckBox('自动处理答题')
        self.auto.setToolTip('章节测试使用本地题库；随堂题默认选 A，答案可能不正确。')
        self.auto.setChecked(self.preferences.value('auto', config.QUIZ_AUTO_ANSWER, type=bool))
        options.addWidget(self.auto)
        options.addStretch()
        outer.addLayout(options)

        begin = QHBoxLayout()
        self.start_button = QPushButton('连接课程，选择起点')
        self.start_button.setObjectName('primary')
        self.start_button.clicked.connect(self.start_run)
        self.resume_button = QPushButton('继续上次播放')
        self.resume_button.clicked.connect(lambda: self.start_run(True))
        for button in (self.start_button, self.resume_button):
            button.setMinimumHeight(38)
            begin.addWidget(button, 1)
        outer.addLayout(begin)
        self.resume_label = label('', 'smallMuted')
        self.resume_label.setTextFormat(Qt.TextFormat.PlainText)
        outer.addWidget(self.resume_label)
        self.course.textChanged.connect(self.update_resume)
        self.update_resume()

        status_card = card()
        status = QVBoxLayout(status_card)
        status.setContentsMargins(16, 14, 16, 14)
        status.setSpacing(8)
        self.status_title = label('从一门课程开始', 'statusTitle', True)
        status.addWidget(self.status_title)
        self.description = label('连接 Edge 并登录后，选择起始小节。', 'muted', True)
        status.addWidget(self.description)
        progress_row = QHBoxLayout()
        self.lesson = label('等待连接课程', 'fieldLabel', True)
        self.lesson.setMinimumWidth(1)
        self.percentage = label('—', 'percent')
        progress_row.addWidget(self.lesson, 1)
        progress_row.addWidget(self.percentage)
        status.addLayout(progress_row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        status.addWidget(self.progress)
        self.clock = label('', 'smallMuted')
        status.addWidget(self.clock)
        self.continue_button = QPushButton('已登录，继续')
        self.continue_button.setObjectName('primary')
        self.continue_button.setMinimumHeight(38)
        self.continue_button.clicked.connect(self.confirm_request)
        self.continue_button.hide()
        status.addWidget(self.continue_button)
        self.hint = label('播放进度不等于平台完成记录，请以平台为准。', 'smallMuted', True)
        status.addWidget(self.hint)
        status.addStretch()
        outer.addWidget(status_card, 1)

        controls = QHBoxLayout()
        self.pause_button = QPushButton('暂停')
        self.stop_button = QPushButton('停止')
        self.pause_button.clicked.connect(self.toggle_pause)
        self.stop_button.clicked.connect(self.stop_run)
        for button in (self.pause_button, self.stop_button):
            button.setMinimumHeight(34)
            button.setEnabled(False)
            controls.addWidget(button, 1)
        outer.addLayout(controls)

        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(2000)
        self.logs.setMinimumHeight(150)
        self.logs.hide()
        outer.addWidget(self.logs, 1)
        footer = QHBoxLayout()
        self.log_toggle = QPushButton('显示运行记录')
        self.log_toggle.clicked.connect(self.toggle_logs)
        export = QPushButton('导出记录')
        export.clicked.connect(self.export_logs)
        help_button = QPushButton('使用说明')
        help_button.clicked.connect(self.show_help)
        for button in (self.log_toggle, export, help_button):
            button.setObjectName('textButton')
            footer.addWidget(button)
        footer.addStretch()
        footer.addWidget(label(VERSION, 'smallMuted'))
        outer.addLayout(footer)

    def write_log(self, line):
        """显示一行运行记录，并自动保存到本机文件"""
        self.logs.appendPlainText(line)
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        self.log_writer.emit(logging.makeLogRecord({'msg': line}))

    def toggle_logs(self):
        show = self.logs.isHidden()
        self.logs.setVisible(show)
        self.log_toggle.setText('收起运行记录' if show else '显示运行记录')
        self.resize(self.width(), self.height() + (170 if show else -170))

    def apply_style(self):
        self.setStyleSheet('''
        QMainWindow, QWidget { background: #F6F7F3; color: #263D34; font-family: "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 13px; }
        #brand { font-size: 21px; font-weight: 600; color: #234B39; }
        #muted { color: #748177; font-size: 13px; }
        #smallMuted { color: #839087; font-size: 11px; }
        #badge { background: #E5EEE1; color: #456442; border-radius: 12px; padding: 7px 12px; font-size: 11px; }
        #card { background: #FFFFFF; border: 1px solid #E3E8DF; border-radius: 15px; }
        #card QLabel, #card QCheckBox { background: transparent; }
        #fieldLabel { font-size: 12px; font-weight: 600; }
        #statusTitle { font-size: 18px; font-weight: 600; color: #234B39; }
        #percent { font-size: 17px; font-weight: 600; }
        #hint { background: #F0F4EA; color: #708264; padding: 12px; border-radius: 9px; font-size: 11px; }
        QLineEdit, QComboBox { background: #FBFCF9; border: 1px solid #DCE3D8; border-radius: 7px; padding: 0 11px; color: #304D3C; }
        QLineEdit:focus, QComboBox:focus { border: 1px solid #4D7756; }
        QComboBox::drop-down { border: none; width: 23px; }
        QComboBox::down-arrow { image: url("__ASSETS__/chevron.svg"); width: 12px; height: 12px; }
        QComboBox QAbstractItemView { background: white; selection-background-color: #EAF0E5; }
        QPushButton { background: #F5F7F1; border: 1px solid #DDE4D8; border-radius: 7px; padding: 6px 12px; font-weight: 500; }
        QPushButton:hover { background: #EAF0E3; }
        QPushButton:disabled { color: #B5BDB3; background: #F4F5F1; border-color: #E9ECE5; }
        QPushButton#primary { background: #24583F; color: #FFFFFF; border: none; font-weight: 600; }
        QPushButton#primary:hover { background: #32704F; }
        QPushButton#primary:disabled { background: #CDD9CA; color: #F7F9F5; }
        QPushButton#textButton { background: transparent; border: none; color: #6C806C; font-size: 11px; }
        QCheckBox { spacing: 8px; font-size: 12px; }
        QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #CAD6C5; border-radius: 4px; background: white; }
        QCheckBox::indicator:checked { background: #24583F; border-color: #24583F; image: url("__ASSETS__/check.svg"); }
        QCheckBox::indicator:disabled { background: #E4EAE0; border-color: #D8E0D2; }
        QProgressBar { background: #EDF1E8; border: none; border-radius: 3px; }
        QProgressBar::chunk { background: #82A06A; border-radius: 3px; }
        QPlainTextEdit { background: #FFFFFF; border: none; color: #6D7E70; font-family: "Menlo", "Consolas", "Microsoft YaHei UI", "PingFang SC"; font-size: 11px; selection-background-color: #DAE8D0; }
        QTreeWidget { background: #FFFFFF; border: 1px solid #DCE3D8; border-radius: 7px; padding: 8px; outline: none; }
        QTreeWidget::item { padding: 5px; }
        QTreeWidget::item:selected { background: #E4EEDD; color: #234B39; border-radius: 4px; }
        '''.replace('__ASSETS__', (Path(__file__).resolve().parent / 'assets').as_posix()))

    def read_bookmark(self, course=None):
        try:
            record = json.loads(str(self.preferences.value(bookmark_slot(course or self.course.text()), '{}')))
            return record if isinstance(record, dict) and all(isinstance(record.get(k), str) for k in ('key','title','chapter','course_key')) else None
        except (ValueError, TypeError):
            return None

    def update_resume(self):
        record = self.read_bookmark()
        self.resume_button.setEnabled(self.worker is None and record is not None)
        text = '上次：' + record['chapter'] + ' / ' + record['title'] if record else '尚无本课程的播放记录'
        self.resume_label.setText(self.resume_label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 400))
        self.resume_label.setToolTip(text + '（应用播放记录，不代表平台完成记录）')

    def dismiss_catalog(self):
        if self.catalog_dialog is not None:
            dialog, self.catalog_dialog = self.catalog_dialog, None
            dialog.blockSignals(True)
            dialog.close()
            dialog.deleteLater()

    def submit_catalog(self, command):
        if self.worker is not None and self.state == 'catalog':
            self.worker.control.catalog_commands.put(command)
            self.description.setText('正在核对并切换起始小节…')
            self.continue_button.hide()

    def start_run(self, resume=False):
        if self.worker is not None:
            return
        name = self.course.text().strip()
        if not name:
            self.course.setFocus()
            self.status_title.setText('请先填写课程名称')
            self.description.setText('填写智慧树课程列表中显示的名称，再点击开始。')
            return
        if not edge_executable():
            QMessageBox.information(self, '需要 Microsoft Edge', '请先安装 Microsoft Edge，再点击开始。')
            QDesktopServices.openUrl(QUrl('https://www.microsoft.com/edge/download'))
            return
        self.preferences.setValue('course', name)
        self.preferences.setValue('speed', self.speed.currentData())
        self.preferences.setValue('auto', self.auto.isChecked())
        self.preferences.sync()
        values = {key: getattr(config, key) for key in dir(config) if key.isupper()}
        values.update(COURSE_NAME=name, SPEED=self.speed.currentData(), QUIZ_AUTO_ANSWER=self.auto.isChecked(), HEADLESS=False,
                      SELECT_START=True, RESUME_LAST=bool(resume), RESUME_RECORD=self.read_bookmark(name))
        self.worker = self.worker_factory(SimpleNamespace(**values))
        self.worker.update.connect(self.on_update)
        self.worker.line.connect(self.write_log)
        self.worker.finished.connect(self.on_finished)
        self.set_busy(True)
        self.progress.setValue(0)
        self.percentage.setText('—')
        self.lesson.setText(name)
        self.clock.setText('等待播放器连接')
        self.current_lesson = None
        self.unfinished = []
        self.write_log(time.strftime('%H:%M:%S') + '  —— 开始新一轮：' + name + ' ——')
        self.worker.start()

    def set_busy(self, busy):
        for field in (self.course, self.speed, self.auto, self.start_button):
            field.setEnabled(not busy)
        self.pause_button.setEnabled(busy)
        self.stop_button.setEnabled(busy)
        self.update_resume()

    def on_update(self, kind, data):
        if kind == 'lesson':
            self.current_lesson = data
            self.preferences.setValue(bookmark_slot(data['course_name']), json.dumps(data, ensure_ascii=False))
            self.preferences.sync()
            self.update_resume()
            self.lesson.setText(data['chapter'] + ' / ' + data['title'])
            self.lesson.setWordWrap(True)
            return
        if kind == 'unfinished':
            self.unfinished.append(data['title'])
            return
        if self.state == 'stopping':
            return
        if kind == 'progress':
            current, duration = data['current'], data['duration']
            if duration > 0 and math.isfinite(duration) and math.isfinite(current):
                pct = min(100, max(0, current / duration * 100))
                self.progress.setValue(round(pct * 10))
                self.percentage.setText(f'{pct:.0f}%')
                self.lesson.setText((self.current_lesson['chapter'] + ' / ' + self.current_lesson['title']) if self.current_lesson else f'第 {data["episode"]} 节视频')
                self.clock.setText(f'{int(current)//60:02d}:{int(current)%60:02d}  /  {int(duration)//60:02d}:{int(duration)%60:02d}')
                self.hint.setText('此处显示视频播放进度；完成情况请以平台记录为准。')
            return
        if kind == 'notice':
            self.hint.setText(data['message'])
            self.write_log(time.strftime('%H:%M:%S') + '  ' + data['message'])
            return
        self.state = kind
        if kind != 'catalog':
            self.dismiss_catalog()
        self.continue_button.hide()
        self.pause_button.setText('暂停')
        self.pause_button.setEnabled(kind in ('running', 'paused'))
        if kind == 'starting':
            self.badge.setText('●  正在连接')
            self.status_title.setText('正在打开 Edge')
            self.description.setText('浏览器打开后，请完成智慧树登录。首次连接可能需要等待片刻。')
        elif kind == 'catalog':
            self.badge.setText('●  选择播放起点')
            self.status_title.setText('课程目录已读取' if data['items'] else '请检查浏览器中的目录')
            self.description.setText('选择起始小节、预览播放顺序，再确认播放。等待选择时视频保持暂停。')
            self.dismiss_catalog()
            self.catalog_dialog = CatalogDialog(data, self)
            self.catalog_dialog.submitted.connect(self.submit_catalog)
            self.catalog_dialog.rejected.connect(self.stop_run)
            self.catalog_dialog.show()
            self.continue_button.setText('打开课程目录')
            self.continue_button.show()
        elif kind == 'request':
            self.badge.setText('●  等待你操作')
            login = data.get('kind') == 'login'
            self.status_title.setText('请在浏览器中登录' if login else '需要你手动处理')
            self.description.setText(data['message'])
            self.continue_button.setText('已登录，继续' if login else '已完成操作，继续')
            self.continue_button.show()
            self.hint.setText('应用会在这里等待，不需要回到终端。')
            QApplication.alert(self, 0)
        elif kind == 'paused':
            self.badge.setText('●  已暂停')
            self.status_title.setText('休息一下，随时继续')
            self.description.setText('自动操作已暂停，检测到的视频也会暂停。点击“继续播放”恢复。')
            self.pause_button.setText('继续播放')
        elif kind == 'manual_quiz':
            self.badge.setText('●  等待你答题')
            self.status_title.setText('请完成随堂题')
            self.description.setText(data['message'])
        elif kind == 'running':
            self.badge.setText('●  运行中')
            self.status_title.setText('正在学习 · ' + self.course.text().strip())
            self.description.setText('保持浏览器打开。需要登录确认或手动答题时，应用会在这里提醒你。')

    def confirm_request(self):
        if self.state == 'catalog' and self.catalog_dialog is not None:
            self.catalog_dialog.show()
            self.catalog_dialog.raise_()
            self.catalog_dialog.activateWindow()
            return
        if self.worker is not None and self.state == 'request':
            self.continue_button.setEnabled(False)
            self.worker.control.continued.set()
            self.continue_button.hide()
            self.continue_button.setEnabled(True)

    def toggle_pause(self):
        if self.worker is None:
            return
        if self.state == 'paused':
            self.worker.control.paused.clear()
            self.pause_button.setEnabled(False)
        elif self.state == 'running':
            self.worker.control.paused.set()
            self.pause_button.setEnabled(False)
            self.status_title.setText('正在暂停…')
            self.description.setText('等待当前页面操作结束，然后暂停视频。')

    def stop_run(self):
        if self.worker is None:
            return
        self.dismiss_catalog()
        self.state = 'stopping'
        self.badge.setText('●  正在停止')
        self.status_title.setText('正在停止并关闭浏览器')
        self.description.setText('等待当前页面操作返回后安全退出，请稍候。')
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.continue_button.hide()
        self.worker.control.stop()

    def on_finished(self):
        self.dismiss_catalog()
        worker = self.worker
        self.worker = None
        self.set_busy(False)
        self.continue_button.hide()
        self.pause_button.setText('暂停')
        self.state = 'idle'
        if worker.outcome == 'error':
            self.badge.setText('●  需要检查')
            self.status_title.setText('本轮运行已中断')
            self.description.setText(worker.detail[:240])
            self.hint.setText('可展开运行记录查看详情；处理问题后可以重新开始。')
        else:
            self.badge.setText('●  已停止' if worker.outcome == 'stopped' else '●  本轮结束')
            self.status_title.setText('已停止，可以重新开始' if worker.outcome == 'stopped' else '本轮运行结束')
            self.description.setText('浏览器已关闭。课程完成情况请在智慧树平台核对。')
            self.hint.setText('课程设置已保存在本机，下次打开无需重新填写。')
        if self.unfinished:
            self.description.setText(self.description.text() + '\n平台未标记完成：' + '、'.join(self.unfinished))
        worker.deleteLater()
        if self.closing:
            self.close()

    def export_logs(self):
        path, _ = QFileDialog.getSaveFileName(self, '导出运行记录', '知课运行记录.txt', '文本文件 (*.txt)')
        if path:
            try:
                Path(path).write_text(self.logs.toPlainText(), encoding='utf-8')
            except OSError as exc:
                QMessageBox.warning(self, '导出失败', str(exc))

    def show_help(self):
        box = QMessageBox(self)
        box.setWindowTitle('知课 · 使用说明')
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(
            '<b>开始使用</b><p>① 填写课程名称，选择倍速，或点击“继续上次播放”。<br>'
            '② 点击连接课程，在打开的 Edge 窗口中登录；登录状态保存在本机，通常不必每次重登。<br>'
            '③ 看到课程列表后自动继续，再在课程目录中选择起始小节与播放方式。<br>'
            '④ 小节记录按课程保存在本机；仅记录上次打开的小节，不代表平台确认完成。<br>⑤ 需要人工答题时，完成并提交后，关闭考试页或点击继续都可以。</p>'
            '<b>完成核对与运行记录</b><p>每节播完后会核对平台的完成标记，未完成时自动重播，最多 2 次。'
            f'运行记录自动保存在本机：<a href="{self.log_file.parent.as_uri()}">打开记录文件夹</a></p>'
            '<b>暂停与停止</b><p>暂停会等待当前页面操作结束；停止会关闭本轮启动的浏览器。'
            '你的其他 Edge 窗口不受影响。</p>'
            '<b>体验版说明</b><p>适用于 Windows 10/11（64 位）及 macOS 14 以上。Mac 请下载与芯片匹配的版本；需要安装 Edge。'
            '题库仅覆盖“运动安全与健康”；自动答案可能不正确。'
            '本地控制流程已验证，真实课程完成情况仍需你登录后核对。</p>')
        box.exec()

    def closeEvent(self, event):
        if self.worker is not None:
            self.closing = True
            self.stop_run()
            event.ignore()
        else:
            self.log_writer.close()
            event.accept()


def main():
    if '--self-check' in sys.argv:
        from desktop_check import run_check
        index = sys.argv.index('--self-check')
        return run_check(sys.argv[index + 1])
    app = QApplication(sys.argv)
    app.setApplicationName('知课')
    app.setApplicationVersion(VERSION)
    app.setOrganizationName('ZhsLocal')
    app.setWindowIcon(app_icon())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
