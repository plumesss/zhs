"""Desktop lesson selection and verified local resume records."""
from course_catalog import (CatalogError, active_lesson, course_key, matching_lesson,
                            pause_video, read_catalog, select_lesson)
import runtime


class LessonSession:
    def __init__(self, page, course_name, items, selected, mode):
        self.page = page
        self.course_name = course_name
        self.identity = course_key(page.url, course_name)
        self.items = items
        self.current = selected
        self.mode = mode
        self.start_key = selected['key']
        self.recorded = None
        self.record()

    def record(self):
        if self.current['key'] == self.recorded:
            return
        # Duplicate titles without a stable identity cannot safely be used for resume.
        if matching_lesson(self.items, self.current) is None:
            return
        self.recorded = self.current['key']
        runtime.notify('lesson', course_name=self.course_name, course_key=self.identity,
                       key=self.current['key'], title=self.current['title'], chapter=self.current['chapter'])

    def observe(self):
        current = active_lesson(self.page)
        if current is None:
            from exam import is_exam_page
            if is_exam_page(self.page):
                if self.mode == 'single':
                    pause_video(self.page)
                    runtime.notify('notice', message='已离开所选视频，单节播放停止。')
                    return False
                return True
            raise CatalogError('无法确认当前小节，已停止自动操作。请重新连接并选择起点。')
        if self.mode == 'single' and current['key'] != self.start_key:
            pause_video(self.page)
            runtime.notify('notice', message='所选小节已结束，平台切换后已停止。')
            return False
        self.current = current
        self.record()
        return True

    def advance(self, after_test=False):
        # The website may already have advanced since the monitor sampled the video.
        actual = active_lesson(self.page)
        if actual is None and after_test:
            actual = matching_lesson(read_catalog(self.page), self.current)
        if actual is None:
            raise CatalogError('目录当前项无法识别，已停止切换，避免跳错小节。')
        if actual['key'] != self.current['key']:
            self.current = actual
            self.record()
            return True
        items = read_catalog(self.page)
        indexes = [i for i, item in enumerate(items) if item['key'] == actual['key']]
        if len(indexes) != 1:
            raise CatalogError('目录有变化，请重新选择起点。')
        index = indexes[0] + 1
        if index >= len(items):
            pause_video(self.page)
            return False
        self.items = items
        self.current = select_lesson(self.page, items[index])
        self.record()
        return True


def choose_start(page, settings):
    control = runtime.current()
    if control is None or not getattr(settings, 'SELECT_START', False):
        return None
    identity = course_key(page.url, settings.COURSE_NAME)
    error = ''
    while True:
        runtime.checkpoint()
        pause_video(page)
        items = read_catalog(page)
        record = getattr(settings, 'RESUME_RECORD', None)
        previous = matching_lesson(items, record, identity)
        if getattr(settings, 'RESUME_LAST', False) and record and previous is None:
            error = '上次记录与当前课程目录不匹配，请重新选择起点。'
        command = control.choose_catalog(items, previous, error)
        if command['action'] == 'refresh':
            error = ''
            continue
        if command['action'] == 'manual':
            runtime.notify('notice', message='使用浏览器当前视频；暂不记录无法识别的小节。')
            runtime.notify('running')
            return None
        try:
            selected = matching_lesson(items, {'key': command.get('key')})
            if selected is None:
                raise CatalogError('请选择一个可识别的视频小节。')
            selected = select_lesson(page, selected)
            session = LessonSession(page, settings.COURSE_NAME, items, selected,
                                    'single' if command.get('mode') == 'single' else 'continuous')
            runtime.notify('running')
            return session
        except CatalogError as exc:
            error = str(exc)
