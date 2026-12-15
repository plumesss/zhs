"""Read and select real sidebar lessons without relying on stored DOM positions."""
import hashlib
import re
import time
import uuid
from urllib.parse import urlsplit, parse_qs
from playwright.sync_api import Error as PlaywrightError
from quiz import dismiss_notification
import runtime


class CatalogError(RuntimeError):
    pass


def course_key(url, name):
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    if not query and '?' in parsed.fragment:
        query = parse_qs(parsed.fragment.split('?', 1)[1])
    for field in ('recruitAndCourseId', 'courseId', 'recruitId', 'courseid'):
        if query.get(field):
            return hashlib.sha256(((parsed.hostname or '') + '/' + field + '=' + query[field][0]).encode()).hexdigest()
    return hashlib.sha256(('name:' + normalized(name)).encode()).hexdigest()


def normalized(text):
    return re.sub(r'\s+', ' ', str(text)).strip()


def bookmark_slot(course_name):
    return 'bookmarks/' + hashlib.sha256(normalized(course_name).encode()).hexdigest()


# Never use the whole document: unrelated menus and test entries are not lessons.
DOM = r"""() => {
 const roots = [...document.querySelectorAll(
   '#videoList, .video-list, .videoList, .chapter-list, .chapterList, .catalog-list, '
   + '.catalog, .chapterCatalog, .videoCatalog, .treeList, .el-tree, [class*="catalog"]')];
 const leaf = '.chapter-item, .chapter-content-second, .video-item, .lesson-item, .section, [data-video-id], [data-lesson-id], .el-tree-node, li';
 const test = '.test-box, .exam-item, .test-item, [data-type="exam"], [data-type="test"]';
 const text = el => (el?.textContent || '').replace(/\s+/g, ' ').trim();
 const path = el => {
   const parts=[];
   while (el && el.nodeType===1) {
     if(el.id) {parts.unshift('#'+CSS.escape(el.id));break;}
     let i=1; for(let s=el.previousElementSibling;s;s=s.previousElementSibling) if(s.tagName===el.tagName)i++;
     parts.unshift(el.tagName.toLowerCase()+':nth-of-type('+i+')');el=el.parentElement;
   }
   return parts.join(' > ');
 };
 const expandable = '[aria-expanded="false"], .el-tree-node:not(.is-expanded)';
 const lessons = root => [...root.querySelectorAll(leaf)].filter(el =>
   !el.closest(test) && !el.querySelector(test) && !el.querySelector(leaf) &&
   !el.matches('[aria-expanded], .chapter, .chapter-box') &&
   !(el.matches('.el-tree-node') && !el.matches('.is-leaf') && el.querySelector('.el-tree-node__expand-icon:not(.is-leaf)')) && text(el));
 const root = roots.filter(el => lessons(el).length || el.querySelector(expandable))
   .sort((a,b) => lessons(b).length-lessons(a).length || b.querySelectorAll(expandable).length-a.querySelectorAll(expandable).length)[0];
 if(!root) return {items:[], expand:[]};
 const entry = el => {if(!el.dataset.zhikeEntry) el.dataset.zhikeEntry='z'+Math.random().toString(36).slice(2); return '[data-zhike-entry="'+el.dataset.zhikeEntry+'"]';};
 const follows = (a,b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
 const current = '.active,.current,.is-current,.is-playing,[aria-current="true"]';
 const tests = [...root.querySelectorAll(test)].filter(el => !el.parentElement.closest(test) && text(el));
 const found = lessons(root);
 // 新版页面的章节名在折叠标题栏里，分成“第一章:”和“导论”两段
 const headings = '.chapter-title, .chapter-name, .chapterName, .chapter-title-box, .el-collapse-item__header, .el-tree-node__content, [data-chapter-title]';
 const headingText = el => {
   const pieces=el.matches('.el-collapse-item__header')?[...el.querySelectorAll('.chapter-title, .chapter-name')]:[];
   return pieces.length?pieces.map(text).join(' '):text(el);
 };
 // 平台完成标记：完成图标，或进度百分比；整个目录都没有标记时视为未知
 const finishIcon = '.finish-icon, .icon-finish, .time_icofinish, .child-check';
 const progress = el => {
   if([...el.querySelectorAll(finishIcon)].some(x => getComputedStyle(x).display!=='none')) return 100;
   const bar=el.querySelector('[role="progressbar"][aria-valuenow], .progress-num');
   const value=parseFloat(bar?.getAttribute('aria-valuenow') ?? bar?.textContent);
   return Number.isNaN(value)?null:value;
 };
 const percents = found.map(progress), marked = percents.some(value => value!==null);
 const repeats = {};
 const items=found.map((el,index) => {
   const target = el.querySelector('a, .video-name, .lesson-name, .item-name, [class*="title"], [class*="name"], .el-tree-node__label') || el;
   let chapter='课程目录';
   for(let parent=el.parentElement;parent && parent!==root.parentElement;parent=parent.parentElement) {
     const heading=[...parent.children].find(child => child!==el && !child.contains(el) &&
       child.matches(headings));
     if(heading && headingText(heading)){chapter=headingText(heading);break;}
   }
   let title=text(target);
   const number=text(el.querySelector('.item-num'));
   if(number && target.matches('.item-name')) title=number+' '+title;
   const stable=['data-video-id','data-lesson-id','data-id'].map(k => el.getAttribute(k) || target.getAttribute(k)).find(Boolean);
   const id=stable || el.id || '';
   if(!id) {  // 同一章内标题完全相同时按出现次序区分
     const name=chapter+' / '+title;
     repeats[name]=(repeats[name]||0)+1;
     if(repeats[name]>1) title+='（第 '+repeats[name]+' 个）';
   }
   const active=el.matches(current) || !!el.querySelector(current);
   const next=found[index+1];
   const exam=tests.find(t => follows(el,t) && (!next || follows(t,next)));
   return {key:id?'id:'+id:'title:'+chapter+' / '+title,chapter,title,
      selector:entry(target), active, exam:exam?entry(exam):null,
      done:marked?percents[index]>=100:null};
 });
 const expand=[...root.querySelectorAll('[aria-expanded="false"], .el-tree-node:not(.is-expanded)')]
   .filter(el => !el.matches('.is-leaf') && !el.querySelector(leaf) &&
     !document.getElementById(el.getAttribute('aria-controls'))?.querySelector(leaf))
   .map(el => el.querySelector('.el-tree-node__expand-icon:not(.is-leaf), [data-expand], .chapter-title, .chapter-name') ||
        (el.matches('button[aria-expanded="false"]')?el:null)).filter(Boolean).map(path);
 return {items,expand,onTest:tests.some(el => el.matches(current) || !!el.querySelector(current) || !!el.parentElement.closest('.chapter-item.current'))};
}"""


def read_catalog(page, expand=True):
    snapshot = page.evaluate(DOM)
    if expand:
        seen = set()
        for _ in range(30):
            runtime.checkpoint()
            candidates = [s for s in snapshot['expand'] if s not in seen]
            if not candidates:
                break
            selector = candidates[0]
            seen.add(selector)
            try:
                page.locator(selector).click(timeout=1500)
                page.wait_for_timeout(150)
            except Exception:
                pass
            snapshot = page.evaluate(DOM)
    return snapshot['items']


def matching_lesson(items, record, identity=None):
    if not isinstance(record, dict) or (identity is not None and record.get('course_key') != identity):
        return None
    matches = [item for item in items if item['key'] == record.get('key')]
    return matches[0] if len(matches) == 1 else None


def active_lesson(page):
    active = [item for item in read_catalog(page, expand=False) if item['active']]
    return active[0] if len(active) == 1 else None


def on_test(page):
    """当前项标记是否落在章节测试上（点过测试入口后会这样，不代表目录失效）"""
    return bool(page.evaluate(DOM).get('onTest'))


def wait_for(page, probe, timeout=10.0):
    """反复读取页面直到有结果；页面正在跳转或刷新时的读取错误不算失败"""
    deadline = time.time() + timeout
    while True:
        runtime.checkpoint()
        try:
            result = probe(page)
            if result:
                return result
        except Exception:
            if page.is_closed():
                raise
        if time.time() >= deadline:
            return None
        page.wait_for_timeout(200)


def pause_video(page):
    page.evaluate("document.querySelector('video')?.pause()")


def click_entry(page, locator):
    """点击目录项；课程提醒弹窗会挡住目录，点不到时先关掉弹窗再点一次"""
    try:
        locator.click(timeout=2000)
    except PlaywrightError:
        dismiss_notification(page)
        try:
            locator.click(timeout=5000)
        except PlaywrightError:
            if page.is_closed():
                raise
            raise CatalogError('所选小节暂时点不到，请在浏览器中关闭遮挡的弹窗后重试。')


def select_lesson(page, selected):
    """Re-resolve by stable identity immediately before pointer-clicking the actual entry."""
    runtime.checkpoint()
    fresh = read_catalog(page)
    target = matching_lesson(fresh, selected)
    if target is None:
        raise CatalogError('这个小节已变化或标题重复，请刷新目录后重新选择。')
    if target['active']:
        pause_video(page)
        return target
    locator = page.locator(target['selector'])
    # Existing hidden rows can sit under collapsed chapters; expand only their ancestors.
    if not locator.is_visible():
        ancestors = locator.evaluate(r"""el => {
          const selectors=[];
          for(let p=el.parentElement;p;p=p.parentElement) {
            if(p.matches('[aria-expanded="false"], .chapter.collapsed, .chapter-box.collapsed, .el-tree-node:not(.is-expanded), .el-collapse-item:not(.is-active)')) {
              const button=p.querySelector(':scope > .chapter-title, :scope > .chapter-name, :scope > .el-collapse-item__header, :scope > .el-tree-node__content > .el-tree-node__expand-icon');
              if(button){const id='zhike-expand-'+selectors.length;button.setAttribute('data-zhike-expand',id);selectors.unshift('[data-zhike-expand="'+id+'"]');}
            }
          }
          return selectors;
        }""")
        for selector in ancestors:
            runtime.checkpoint()
            click_entry(page, page.locator(selector))
    marker = uuid.uuid4().hex
    page.evaluate("""marker => {
      const v=document.querySelector('video');
      const state={old:v, src:v?.currentSrc, stream:v?.srcObject, loaded:false};
      window.__zhikeLoad={marker,state};
      state.listener=() => { state.loaded=true; };
      document.addEventListener('loadedmetadata',state.listener,true);
    }""", marker)
    try:
        click_entry(page, locator)
        for _ in range(100):
            runtime.checkpoint()
            current = active_lesson(page)
            pause_video(page)
            ready = page.evaluate("""marker => {
              const load=window.__zhikeLoad, v=document.querySelector('video');
              if(!v || !load || load.marker!==marker) return false;
              const s=load.state;
              return v.readyState>=1 && (s.loaded || v!==s.old || v.currentSrc!==s.src || v.srcObject!==s.stream);
            }""", marker)
            if current and current['key'] == target['key'] and ready:
                return current
            page.wait_for_timeout(150)
    finally:
        page.evaluate("""() => {
          const s=window.__zhikeLoad?.state;
          if(s) document.removeEventListener('loadedmetadata',s.listener,true);
          delete window.__zhikeLoad;
        }""")
    raise CatalogError('尚未确认播放器已切换到所选小节，请在浏览器中检查后重试。')
