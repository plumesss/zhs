"""The lesson picker is a Qt view; it never touches browser objects."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                              QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)


class CatalogDialog(QDialog):
    submitted = Signal(dict)

    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.setWindowTitle('选择起始小节 · 知课')
        self.resize(740, 650)
        self.setMinimumSize(620, 520)
        box = QVBoxLayout(self)
        box.setContentsMargins(25, 24, 25, 24)
        box.setSpacing(12)
        title = QLabel('从哪一节开始？')
        title.setObjectName('statusTitle')
        box.addWidget(title)
        subtitle = QLabel('这里读取当前课程的真实目录。先选小节，再确认播放方式。')
        subtitle.setWordWrap(True)
        subtitle.setObjectName('muted')
        box.addWidget(subtitle)
        self.error = QLabel(data.get('error') or ('' if data['items'] else '暂未识别课程目录。可在浏览器中展开目录后刷新，或手动选择视频再继续。'))
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setWordWrap(True)
        self.error.setObjectName('hint')
        self.error.setVisible(bool(self.error.text()))
        box.addWidget(self.error)
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索章节或小节标题')
        self.search.setMinimumHeight(36)
        self.search.textChanged.connect(self.filter_items)
        box.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(190)
        self.tree.setIndentation(20)
        box.addWidget(self.tree, 1)
        self.mode = QComboBox()
        self.mode.addItem('从这里连续播放', 'continuous')
        self.mode.addItem('只播放这一节', 'single')
        self.mode.setMinimumHeight(38)
        self.mode.currentIndexChanged.connect(self.update_preview)
        box.addWidget(self.mode)
        self.preview = QLabel('请选择一个视频小节。')
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setWordWrap(True)
        self.preview.setMinimumHeight(64)
        self.preview.setObjectName('hint')
        box.addWidget(self.preview)
        row = QHBoxLayout()
        self.refresh_button = QPushButton('刷新目录')
        self.refresh_button.clicked.connect(lambda: self.send({'action': 'refresh'}))
        row.addWidget(self.refresh_button)
        self.previous_button = QPushButton('定位上次播放')
        self.previous_button.setEnabled(bool(data.get('previous')))
        self.previous_button.clicked.connect(self.select_previous)
        row.addWidget(self.previous_button)
        row.addStretch()
        self.play_button = QPushButton('确认并播放 →')
        self.play_button.setObjectName('primary')
        self.play_button.setMinimumHeight(39)
        self.play_button.clicked.connect(self.choose)
        row.addWidget(self.play_button)
        box.addLayout(row)
        foot = QHBoxLayout()
        manual = QPushButton('使用浏览器当前视频（连续播放）')
        manual.setObjectName('textButton')
        manual.clicked.connect(lambda: self.send({'action': 'manual'}))
        foot.addWidget(manual)
        foot.addStretch()
        cancel = QPushButton('取消并停止')
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        box.addLayout(foot)
        self.tree.currentItemChanged.connect(self.update_preview)
        self.populate()

    def populate(self):
        chapters = {}
        preferred = self.data.get('previous')
        selected = None
        for lesson in self.data['items']:
            chapter = chapters.get(lesson['chapter'])
            if chapter is None:
                chapter = QTreeWidgetItem(self.tree, [lesson['chapter']])
                chapter.setFlags(chapter.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                chapter.setExpanded(True)
                chapters[lesson['chapter']] = chapter
            item = QTreeWidgetItem(chapter, [lesson['title']])
            item.setData(0, Qt.ItemDataRole.UserRole, lesson)
            item.setToolTip(0, lesson['chapter'] + ' / ' + lesson['title'])
            if preferred and lesson['key'] == preferred['key']:
                selected = item
            elif preferred is None and lesson['active']:
                selected = item
        if selected is not None:
            self.tree.setCurrentItem(selected)
            self.tree.scrollToItem(selected)
        self.update_preview()

    def filter_items(self, text):
        text = text.strip().casefold()
        for i in range(self.tree.topLevelItemCount()):
            chapter = self.tree.topLevelItem(i)
            visible = False
            for j in range(chapter.childCount()):
                child = chapter.child(j)
                match = text in (chapter.text(0) + ' ' + child.text(0)).casefold()
                child.setHidden(not match)
                visible |= match
            chapter.setHidden(not visible)
        self.update_preview()

    def selected(self):
        item = self.tree.currentItem()
        if item is None or item.isHidden() or (item.parent() and item.parent().isHidden()):
            return None
        return item.data(0, Qt.ItemDataRole.UserRole)

    def select_previous(self):
        self.search.clear()
        key = self.data['previous']['key']
        for i in range(self.tree.topLevelItemCount()):
            chapter = self.tree.topLevelItem(i)
            for j in range(chapter.childCount()):
                item = chapter.child(j)
                if item.data(0, Qt.ItemDataRole.UserRole)['key'] == key:
                    self.tree.setCurrentItem(item)
                    self.tree.scrollToItem(item)
                    return

    def update_preview(self, *_):
        selected = self.selected()
        unique = selected is not None and sum(x['key'] == selected['key'] for x in self.data['items']) == 1
        self.play_button.setEnabled(unique)
        if not unique:
            self.preview.setText('请选择一个可唯一识别的视频小节。标题重复且没有小节编号时，请在浏览器中手动选择。')
            return
        if self.mode.currentData() == 'single':
            self.preview.setText('仅播放：' + selected['chapter'] + ' / ' + selected['title'] + '\n本节结束后停止，不自动处理后续章节测试。')
        else:
            index = next(i for i, item in enumerate(self.data['items']) if item['key'] == selected['key'])
            upcoming = self.data['items'][index:index + 3]
            self.preview.setText('待播顺序：' + ' → '.join(x['title'] for x in upcoming) +
                                 (' → …' if index + 3 < len(self.data['items']) else '') +
                                 '\n从选中小节开始，之后按课程顺序播放。')

    def choose(self):
        selected = self.selected()
        if selected and self.play_button.isEnabled():
            self.send({'action': 'select', 'key': selected['key'], 'mode': self.mode.currentData()})

    def send(self, command):
        command['request_id'] = self.data['request_id']
        self.submitted.emit(command)
        self.accept()
