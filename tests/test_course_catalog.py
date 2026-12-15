"""Real-browser directory and switching checks; no platform credentials required."""
from pathlib import Path
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock, patch
import runtime
from course_catalog import (CatalogError, active_lesson, bookmark_slot, course_key,
                            matching_lesson, read_catalog, select_lesson)
from playback_session import LessonSession, choose_start
from platform_support import edge_executable, edge_launch_options
FIXTURE = Path(__file__).resolve().parents[1] / 'assets/course_fixture.html'

def row(number, name, kind='chapter-item', extra='', inner=''):
    return (f'<div class="{kind}"><div class="item-box">{extra}<div class="item-num">{number}</div>'
            f'<div class="item-name">{name}</div></div>{inner}</div>')

def collapse(index, title, name, rows, opened):
    state = 'is-active' if opened else ''
    return (f'<div class="el-collapse-item {state}"><div class="el-collapse-item__header {state}" role="button" '
            f'aria-expanded="{str(opened).lower()}" aria-controls="content-{index}" onclick="toggle(this)">'
            f'<span class="el-collapse-item__title"><div class="chapter-first"><div class="left">'
            f'<div class="chapter-title">{title}</div><div class="chapter-name">{name}</div></div></div></span></div>'
            f'<div class="el-collapse-item__wrap" id="content-{index}" style="{"" if opened else "display:none"}">'
            f'<div class="chapter-content">{rows}</div><div class="test-box"><span>测试</span></div></div></div>')

# 结构取自公开的智慧树新版课程页（目录为 el-collapse，小节最多三级，没有稳定编号）；课程内容为虚构。
NEW_LAYOUT = ('<div class="course-catalog"><div class="catalog-com"><div class="course-name">本地课</div>'
    + collapse(1, '第一章:', '导论', row('1.1', '课程介绍', 'chapter-item current',
               '<div class="el-progress" role="progressbar" aria-valuenow="3"></div>')
               + row('1.2', '小结', extra='<img class="finish-icon">'), True)
    + collapse(2, '第二章:', '实践', row('2.1', '练习', inner=row('2.1.1', '准备', 'chapter-content-second')
               + row('2.1.2', '小结', 'chapter-content-second')) + row('', '讨论') + row('', '讨论'), False)
    + """</div></div><video></video><script>
window.toggles=0;window.clicked=[];
function toggle(h){window.toggles++;const open=h.getAttribute('aria-expanded')!=='true';h.setAttribute('aria-expanded',open);
 h.parentElement.classList.toggle('is-active',open);h.nextElementSibling.style.display=open?'':'none';}
document.querySelectorAll('.chapter-item,.chapter-content-second').forEach(e=>e.onclick=ev=>{ev.stopPropagation();
 if(e.querySelector('.chapter-content-second'))return;
 document.querySelectorAll('.current').forEach(x=>x.classList.remove('current'));e.classList.add('current');
 window.clicked.push(e.textContent);const c=document.createElement('canvas');c.getContext('2d');
 const v=document.querySelector('video');v.srcObject=c.captureStream(10);setInterval(()=>c.getContext('2d').fillRect(0,0,9,9),50);});
</script>""")

class IdentityTests(unittest.TestCase):
    def test_course_ids_and_names_are_isolated(self):
        self.assertNotEqual(course_key('https://x/?courseId=1', '同名课'), course_key('https://x/?courseId=2', '同名课'))
        self.assertEqual(course_key('https://x/#/study?courseId=1','a'), course_key('https://x/?courseId=1','b'))
        self.assertEqual(bookmark_slot('  我的课  '), bookmark_slot('我的课'))
        self.assertNotEqual(bookmark_slot('课程甲'), bookmark_slot('课程乙'))
        item={'key':'1'}
        self.assertIsNone(matching_lesson([item,item], item))
        self.assertIsNone(matching_lesson([item], dict(key='1',course_key='old'), 'new'))
        self.assertIsNone(matching_lesson([item], {'key':'deleted'}))

    def test_stale_picker_commands_are_ignored_and_stop_cancels(self):
        seen=[]
        control=runtime.Controller(lambda kind,data: seen.append(data))
        control.catalog_commands.put(dict(request_id='old',action='select'))
        def answer():
            import time
            while not seen: time.sleep(.01)
            control.catalog_commands.put(dict(request_id=seen[0]['request_id'],action='refresh'))
        thread=threading.Thread(target=answer);thread.start()
        self.assertEqual(control.choose_catalog([])['action'],'refresh')
        thread.join()
        control.stop()
        with self.assertRaises(runtime.RunStopped): control.choose_catalog([])

    def test_single_ended_never_answers_test_or_advances(self):
        from monitor import monitor_and_advance
        session=Mock(mode='single');session.observe.return_value=True
        with patch('monitor.time.sleep'), patch('monitor.handle_all_popups',return_value=False), patch('monitor.get_video_info',side_effect=[dict(currentTime=8.5,duration=10,ended=False,paused=False,rate=1), dict(currentTime=10,duration=10,ended=True,paused=True,rate=1)]), patch('monitor.next_item_is_test') as next_test, patch('monitor.handle_chapter_test') as exam:
            monitor_and_advance(Mock(),Mock(),1,switch_at_progress=80,lesson_session=session)
        next_test.assert_not_called();exam.assert_not_called();session.advance.assert_not_called()

@unittest.skipUnless(edge_executable(), 'Local Edge required')
class CatalogBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw=sync_playwright().start()
        cls.browser=cls.pw.chromium.launch(**edge_launch_options(),headless=True)
    @classmethod
    def tearDownClass(cls):
        cls.browser.close();cls.pw.stop()
    def setUp(self):
        self.page=self.browser.new_page()
        self.page.set_content(FIXTURE.read_text(encoding='utf-8'))
        self.page.wait_for_function("document.querySelector('video').readyState>=2")
    def tearDown(self): self.page.close()

    def test_directory_excludes_tests_menus_headers_and_reads_collapsed(self):
        items=read_catalog(self.page)
        self.assertEqual([x['key'] for x in items],['id:v1','id:v2','id:v3'])
        self.assertEqual(items[-1]['chapter'],'第二章 · 实践')
        self.assertEqual(active_lesson(self.page)['key'],'id:v1')

    def test_selection_waits_for_actual_new_video_and_expands_chapter(self):
        selected=select_lesson(self.page,read_catalog(self.page)[2])
        self.assertEqual(selected['key'],'id:v3')
        self.assertEqual(self.page.evaluate('window.videoLesson'),'v3')
        self.assertTrue(self.page.evaluate("document.querySelector('video').paused"))

    def test_new_layout_chapters_numbers_and_third_level(self):
        self.page.set_content(NEW_LAYOUT)
        items=read_catalog(self.page)
        self.assertEqual([(x['chapter'],x['title']) for x in items],[
            ('第一章: 导论','1.1 课程介绍'),('第一章: 导论','1.2 小结'),
            ('第二章: 实践','2.1.1 准备'),('第二章: 实践','2.1.2 小结'),
            ('第二章: 实践','讨论'),('第二章: 实践','讨论（第 2 个）')])
        self.assertEqual(len({x['key'] for x in items}),6)
        self.assertEqual(active_lesson(self.page)['title'],'1.1 课程介绍')
        self.assertEqual([bool(x['exam']) for x in items],[False,True,False,False,False,True])
        self.assertEqual([x['done'] for x in items],[False,True,False,False,False,False])
        self.assertEqual(self.page.evaluate('window.toggles'),0)  # 内容已在页面中，不必逐章展开

    def test_new_layout_selects_lesson_inside_collapsed_chapter(self):
        self.page.set_content(NEW_LAYOUT)
        selected=select_lesson(self.page,read_catalog(self.page)[3])
        self.assertEqual(selected['title'],'2.1.2 小结')
        self.assertEqual(self.page.evaluate('window.clicked'),['2.1.2小结'])
        from exam import next_item_is_test
        self.assertFalse(next_item_is_test(self.page))

    def test_notice_covering_a_collapsed_chapter_is_closed_first(self):
        self.page.set_content(NEW_LAYOUT+'''<div class="el-overlay ss2077-custom-modal" style="position:fixed;inset:0">
            <header>课程提醒<i class="icon" onclick="this.closest('.el-overlay').remove()">X</i></header></div>''')
        self.assertEqual(select_lesson(self.page,read_catalog(self.page)[3])['title'],'2.1.2 小结')

    def test_new_layout_third_level_lesson_is_not_followed_by_test_early(self):
        from exam import next_item_is_test
        rows=row('1.1','练习',inner=row('1.1.1','甲','chapter-content-second current')+row('1.1.2','乙','chapter-content-second'))
        self.page.set_content('<div class="catalog-com">'+collapse(1,'第一章:','导论',rows,True)+'</div>')
        self.assertFalse(next_item_is_test(self.page))

    def test_completion_is_unknown_when_the_page_shows_no_marks(self):
        self.assertEqual([x['done'] for x in read_catalog(self.page)],[None,None,None])

    def test_stored_dom_position_is_not_used_after_reordering(self):
        selected=read_catalog(self.page)[1]
        self.page.evaluate("document.querySelector('.chapter ul').prepend(document.querySelector('[data-video-id=v2]'))")
        self.assertEqual(select_lesson(self.page, selected)['key'],'id:v2')
        self.assertEqual(self.page.evaluate('window.clicks'),['v2'])

    def test_removed_or_duplicated_entry_is_rejected_without_click(self):
        selected=read_catalog(self.page)[1]
        self.page.evaluate("document.querySelector('[data-video-id=v2]').remove()")
        with self.assertRaises(CatalogError):select_lesson(self.page,selected)
        self.page.evaluate("document.querySelector('.chapter ul').append(document.querySelector('[data-video-id=v1]').cloneNode(true))")
        self.assertIsNone(matching_lesson(read_catalog(self.page),{'key':'id:v1'}))
        self.assertEqual(self.page.evaluate('window.clicks'),[])

    def test_fully_lazy_chapter_loads_and_is_not_a_lesson(self):
        self.page.set_content('''<div class="catalog"><li class="chapter" aria-expanded="false"><button data-expand onclick="this.parentElement.setAttribute('aria-expanded','true');this.parentElement.insertAdjacentHTML('beforeend','<ul><li data-video-id=lazy>延迟加载的小节</li></ul>')">第一章</button></li></div>''')
        self.assertEqual([x['key'] for x in read_catalog(self.page)], ['id:lazy'])

    def test_platform_auto_next_does_not_double_advance(self):
        items=read_catalog(self.page)
        session=LessonSession(self.page,'本地课',items,items[0],'continuous')
        select_lesson(self.page,items[1])
        self.assertTrue(session.advance())
        self.assertEqual(session.current['key'],'id:v2')
        self.assertEqual(self.page.evaluate('window.clicks'),['v2'])
        self.assertTrue(session.advance())
        self.assertEqual(session.current['key'],'id:v3')
        self.assertFalse(session.advance())

    def test_single_stops_if_platform_auto_advances(self):
        items=read_catalog(self.page)
        events=[];control=runtime.Controller(lambda kind,data:events.append((kind,data)))
        token=runtime.bind(control)
        try:
            session=LessonSession(self.page,'本地课',items,items[0],'single')
            select_lesson(self.page,items[1])
            self.assertFalse(session.observe())
            self.assertTrue(self.page.evaluate("document.querySelector('video').paused"))
            self.assertEqual([data['key'] for kind,data in events if kind=='lesson'],['id:v1'])
        finally:runtime.unbind(token)

    def test_marker_advances_before_old_ended_video_is_replaced(self):
        items=read_catalog(self.page)
        session=LessonSession(self.page,'本地课',items,items[0],'continuous')
        self.page.locator(items[1]['selector']).click()
        self.assertEqual(self.page.evaluate('window.videoLesson'),'v1')
        self.assertTrue(session.observe())
        self.assertEqual(session.current['key'],'id:v2')
        self.assertEqual(self.page.evaluate('window.videoLesson'),'v2')
        self.assertEqual(self.page.evaluate('window.clicks'),['v2'])

    def test_missing_resume_reopens_picker_and_does_not_guess(self):
        control=runtime.Controller();control.page=self.page
        record=dict(key='deleted',course_key=course_key(self.page.url,'本地课'))
        observed=[]
        def picker(items,previous,error):
            observed.append((previous,error))
            return dict(action='select',key='id:v2',mode='single')
        control.choose_catalog=picker
        token=runtime.bind(control)
        try:
            result=choose_start(self.page,SimpleNamespace(SELECT_START=True,COURSE_NAME='本地课',RESUME_RECORD=record,RESUME_LAST=True))
            self.assertEqual(result.current['key'],'id:v2')
            self.assertEqual(result.mode,'single')
            self.assertIsNone(observed[0][0]);self.assertIn('不匹配',observed[0][1])
        finally:runtime.unbind(token)
