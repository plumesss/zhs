"""Desktop lesson selection and verified local resume records."""
import logging
from playwright.sync_api import Error as PlaywrightError
from course_catalog import (CatalogError, active_lesson, course_key, matching_lesson, on_test,
                            pause_video, read_catalog, select_lesson, wait_for)
import runtime

log = logging.getLogger('zhihuishu')
MARK_WAIT = 10    # 播完后等平台更新完成标记的秒数
MAX_REPLAYS = 2  # 平台没有标记完成时，每节最多重播的次数


class LessonSession:
    def __init__(self, page, course_name, items, selected, mode):
        self.page = page
        self.url = page.url
        self.course_name = course_name
        self.identity = course_key(page.url, course_name)
        self.items = items
        self.current = selected
        self.mode = mode
        self.start_key = selected['key']
        self.recorded = None
        self.near_end = False  # 由监控循环更新：视频是否已接近或到达结尾
        self.settled = None    # 已核对过完成标记的小节
        self.replays = {}
        self.no_marks = False  # 刷新后仍没有任何完成标记：不再逐节等待
        self.capture_player()
        self.record()

    def capture_player(self):
        self.page.evaluate("""() => {
          if(window.__zhikeMetadataCount===undefined) {
            window.__zhikeMetadataCount=0;
            document.addEventListener('loadedmetadata', event => {
              if(event.target===document.querySelector('video')) window.__zhikeMetadataCount++;
            },true);
          }
          const v=document.querySelector('video');
          window.__zhikeObservedPlayer={video:v,src:v?.currentSrc,stream:v?.srcObject,count:window.__zhikeMetadataCount};
        }""")

    def confirm_external(self, current):
        # Some sites update the directory marker before replacing the old,
        # ended video. Do not use that old video's end state for the new lesson.
        for _ in range(100):
            runtime.checkpoint()
            pause_video(self.page)
            ready=self.page.evaluate("""() => {
              const v=document.querySelector('video'), old=window.__zhikeObservedPlayer;
              return !!(v && v.readyState>=1 && (!old ||  // 页面刚刷新过，没有旧视频可混淆
                v!==old.video || v.currentSrc!==old.src || v.srcObject!==old.stream || window.__zhikeMetadataCount>old.count));
            }""")
            actual=active_lesson(self.page)
            if actual and actual['key'] != current['key']:
                raise CatalogError('平台连续切换了小节，请重新选择起点。')
            if ready and actual:
                self.capture_player()
                self.current=current
                self.near_end=False
                self.record()
                from player import click_play
                click_play(self.page)
                return
            self.page.wait_for_timeout(150)
        self.recover(current)

    def recover(self, lesson, reason='课程页面状态异常'):
        """重新打开课程页并回到 lesson，代替中断后让用户重新连接"""
        for attempt in range(4):
            if attempt == 3:
                runtime.request_user('课程页面没有正常加载。请在 Edge 中确认课程视频页已打开，然后继续。')
            log.info('[恢复] %s，正在重新打开页面并回到「%s」', reason, lesson['title'])
            try:
                if self.page.url == self.url:
                    self.page.reload(wait_until='domcontentloaded', timeout=30000)
                else:
                    self.page.goto(self.url, wait_until='domcontentloaded', timeout=30000)
            except Exception as exc:
                if self.page.is_closed():
                    raise
                log.warning('[恢复] 页面打开失败：%s', exc)
                continue
            if not wait_for(self.page, read_catalog):
                continue
            try:
                self.current = select_lesson(self.page, lesson)
            except (CatalogError, PlaywrightError) as exc:
                if self.page.is_closed():
                    raise
                log.warning('[恢复] %s', str(exc).splitlines()[0])
                continue
            self.items = read_catalog(self.page)
            self.capture_player()
            self.record()
            log.info('[恢复] 已回到「%s」，继续播放', lesson['title'])
            return
        raise CatalogError('多次尝试后课程页面仍无法恢复，请检查网络后重新开始。')

    def completed(self):
        """等平台更新当前小节的完成标记：True 已完成，False 未完成，None 页面没有可识别的标记"""
        state = {}

        def probe(page):
            lesson = matching_lesson(read_catalog(page, expand=False), self.current)
            if lesson:
                state['done'] = lesson['done']
            return state.get('done')
        wait_for(self.page, probe, timeout=0 if self.no_marks else MARK_WAIT)
        return state.get('done')

    def settle(self):
        """视频播完后核对平台完成标记。返回 False 表示没有完成，已从头重播本节"""
        key, title = self.current['key'], self.current['title']
        if self.settled == key:
            return True
        done = self.completed()
        if not done and not self.no_marks:
            self.recover(self.current, '还没有看到完成标记')
            done = self.completed()
        count = self.replays.get(key, 0)
        if done is False and count < MAX_REPLAYS:
            self.replays[key] = count + 1
            message = f'平台未标记「{title}」完成，重播第 {count + 1} 次（最多 {MAX_REPLAYS} 次）。'
            runtime.notify('notice', message=message)
            from player import click_play
            self.near_end = False
            self.page.evaluate("() => { const v=document.querySelector('video'); if(v) v.currentTime=0; }")
            click_play(self.page)
            return False
        self.settled = key
        if done:
            log.info('[完成] 平台已标记「%s」完成', title)
        elif done is False:
            log.warning('[完成] 重播 %d 次后平台仍未标记「%s」完成，先继续后面的内容', MAX_REPLAYS, title)
            runtime.notify('unfinished', title=title)
        elif not self.no_marks:
            self.no_marks = True
            message = '页面上没有可识别的完成标记，无法自动核对，请到平台确认完成情况。'
            runtime.notify('notice', message=message)
        return True

    def next_test(self):
        """紧跟在当前小节后面的章节测试入口；没有则返回 None。按小节身份定位，不依赖标记位置"""
        lesson = matching_lesson(wait_for(self.page, read_catalog) or [], self.current)
        return self.page.locator(lesson['exam']) if lesson and lesson['exam'] else None

    def return_to_course(self):
        """测试在原标签页打开时，回到课程页"""
        self.recover(self.current)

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
        def locate(page):
            return active_lesson(page) or (on_test(page) and 'test') or (is_exam_page(page) and 'test')
        from exam import is_exam_page
        current = wait_for(self.page, locate)
        if current is None:
            if self.mode == 'single':
                pause_video(self.page)
                raise CatalogError('无法确认当前小节，单节播放已停止。')
            self.recover(self.current)
            return True
        if current == 'test':
            if self.mode == 'single':
                pause_video(self.page)
                runtime.notify('notice', message='已离开所选视频，单节播放停止。')
                return False
            return True
        if current['key'] != self.current['key'] and self.near_end and self.settled != self.current['key']:
            # 平台在视频结束时自己切走了：先核对刚播完的那一节
            pause_video(self.page)
            if not self.settle():
                return True
            if self.mode == 'continuous':
                return self.advance()
        if self.mode == 'single' and current['key'] != self.start_key:
            pause_video(self.page)
            runtime.notify('notice', message='所选小节已结束，平台切换后已停止。')
            return False
        if current['key'] != self.current['key']:
            self.confirm_external(current)
        return True

    def advance(self, after_test=False):
        # The website may already have advanced since the monitor sampled the video.
        items = wait_for(self.page, read_catalog)
        if not items:
            self.recover(self.current)
            items = self.items
        indexes = [i for i, item in enumerate(items) if item['key'] == self.current['key']]
        if len(indexes) != 1:
            raise CatalogError('目录有变化，请重新选择起点。')
        index = indexes[0] + 1
        following = items[index] if index < len(items) else None
        actual = active_lesson(self.page)
        # 测试结束后页面可能刷新并把标记放回别的小节，此时只认“正好是下一节”。
        if actual and actual['key'] != self.current['key'] and (
                not after_test or (following and actual['key'] == following['key'])):
            self.confirm_external(actual)
            return True
        if following is None:
            pause_video(self.page)
            return False
        self.items = items
        try:
            self.current = select_lesson(self.page, following)
        except (CatalogError, PlaywrightError):
            if self.page.is_closed():
                raise
            self.recover(following)
            return True
        self.capture_player()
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
        wait_for(page, read_catalog)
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
