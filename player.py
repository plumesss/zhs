"""智慧树自动播放 - 视频播放控制"""
import re, time, logging, unicodedata
import runtime
from course_catalog import wait_for

log = logging.getLogger("zhihuishu")


def _wait_course_page(page, home_url):
    """点击课程后等待离开首页且播放器出现；视频页一直有网络请求，不能等网络空闲"""
    deadline = time.time() + 15
    while time.time() < deadline:
        runtime.checkpoint()
        try:
            if page.url != home_url and page.locator("video").count() > 0:
                return
        except Exception:
            pass  # 页面正在跳转
        page.wait_for_timeout(200)


def enter_course(page, name: str):
    """在共享课下点击目标课程进入学习"""
    current_url = page.url
    if "study" in current_url and "recruitAndCourseId" in current_url:
        log.info("[课程] 已在课程页面内，跳过选课步骤")
        return True

    # ── 等待首页加载 ──
    log.info("[课程] 等待首页加载...")
    try:
        page.wait_for_selector(".courseName, li.blackFont", timeout=10000)
    except Exception:
        pass

    # ── 第一步：点击「共享课」标签（确保共享课列表可见）──
    log.info("[课程] 切换到「共享课」标签...")
    shared_tab_selectors = [
        "li.blackFont:has-text('共享课')",
        "li:has-text('共享课')",
        "text=共享课",
        "span:has-text('共享课')",
        "div:has-text('共享课')",
    ]
    clicked_tab = False
    for sel in shared_tab_selectors:
        try:
            tab = page.locator(sel)
            if tab.count() > 0:
                tab.first.click()
                log.info("[课程] 已点击「共享课」标签 (selector: %s)", sel)
                clicked_tab = True
                try:
                    page.locator(".courseName", has_text=name).first.wait_for(timeout=3000)
                except Exception:
                    pass
                break
        except Exception:
            continue
    if not clicked_tab:
        log.warning("[课程] 未找到「共享课」标签，尝试直接查找课程")

    # ── 第二步：在共享课列表中点击目标课程 ──
    log.info("[课程] 查找课程「%s」...", name)

    # 方式1：通过 .courseName 匹配（首页共享课卡片内的课程名）
    try:
        course_name_els = page.locator(".courseName")
        count = course_name_els.count()
        log.info("[课程] .courseName 元素数量: %d", count)
        if count > 0:
            for i in range(count):
                try:
                    txt = course_name_els.nth(i).inner_text()
                    if name in txt:
                        log.info("[课程] 找到课程卡片: %s", txt.strip())
                        # 点击 .item-left-course（课程卡片左侧可点击区域）进入课程
                        card = course_name_els.nth(i).locator("..")
                        card.click()
                        log.info("[课程] 已点击课程卡片，等待页面跳转...")
                        _wait_course_page(page, current_url)
                        return True
                except Exception as e:
                    log.debug("[课程] 点击课程卡片异常: %s", e)
                    continue
    except Exception as e:
        log.debug("[课程] .courseName 查找异常: %s", e)

    # 方式2：通过 dt 内文本匹配
    try:
        dt_els = page.locator("dt")
        dt_count = dt_els.count()
        log.info("[课程] dt 元素数量: %d", dt_count)
        if dt_count > 0:
            for i in range(dt_count):
                try:
                    txt = dt_els.nth(i).inner_text()
                    if name in txt:
                        log.info("[课程] 找到课程 (dt): %s", txt.strip()[:50])
                        dt_els.nth(i).click()
                        _wait_course_page(page, current_url)
                        return True
                except Exception:
                    continue
    except Exception:
        pass

    # 方式3：兜底文本匹配
    try:
        text_match = page.locator(f"text={name}")
        if text_match.count() > 0:
            log.info("[课程] 通过文本匹配点击课程")
            text_match.first.click()
            _wait_course_page(page, current_url)
            return True
    except Exception:
        pass

    log.error("[课程] 未找到课程「%s」", name)
    return False


def opened_course_name(page) -> str:
    """课程页上显示的课程名；读不到返回空串"""
    return page.evaluate("""() => {
        for (const sel of ['.course-name', '.source-name', '.top-back-box > span:nth-child(2)']) {
            const el = document.querySelector(sel);
            const name = (el?.getAttribute('title') || el?.textContent || '').replace(/^\\s*课程名称[:：]/, '').trim();
            if (name) return name;
        }
        return '';
    }""")


def confirm_course(page, name: str):
    """核对打开的是不是所填课程；不符时请用户换课，或确认就用这门课"""
    plain = lambda text: re.sub(r"[\s《》]", "", unicodedata.normalize("NFKC", text)).casefold()
    matches = lambda actual: bool(actual) and (plain(name) in plain(actual) or plain(actual) in plain(name))
    actual = wait_for(page, opened_course_name, timeout=5)
    if not actual:
        log.info("[课程] 页面上没有读到课程名，请自行核对打开的课程")
    elif matches(actual):
        log.info("[课程] 已核对课程：%s", actual)
    else:
        log.warning("[课程] 打开的是「%s」，与填写的「%s」不符", actual, name)
        runtime.request_user(
            f"打开的是《{actual}》，与填写的《{name}》不符。请在当前标签页换到正确的课程；"
            "如果要学的就是打开的这门课，直接点继续。",
            done=lambda: matches(opened_course_name(page)))


def set_speed(page, speed: float):
    """设置视频播放倍速"""
    log.info("[倍速] 设置倍速 x%.1f", speed)

    # ── 直接设置 playbackRate ──
    try:
        result = page.evaluate(f"""() => {{
            const v = document.querySelector('video');
            if (!v) return {{ ok: false, reason: 'no video element' }};
            v.playbackRate = {speed};
            return {{ ok: true, rate: v.playbackRate }};
        }}""")
        if result.get("ok"):
            actual = result["rate"]
            if abs(actual - speed) < 0.01:
                log.info("[倍速] 已设置为 x%.1f", actual)
            else:
                log.warning("[倍速] 期望 x%.1f, 实际 x%.1f", speed, actual)
        else:
            log.warning("[倍速] 设置失败: %s", result.get("reason"))
    except Exception as e:
        log.warning("[倍速] 设置异常: %s", e)

    # ── 播放器没有保持住时，再从倍速菜单里选 ──
    page.wait_for_timeout(200)
    try:
        if abs(page.evaluate("document.querySelector('video')?.playbackRate || 0") - speed) < 0.01:
            return
    except Exception:
        pass
    # 必须整段文字就是该倍速：只按“包含 1”查找会点到“1.1 某某小节”而跳节
    short = re.escape(f"{speed:g}")
    full = short if "." in short else short + r"\.0"
    option = re.compile(rf"^\s*(?:{full}\s*(?:倍速?|[xX×])?|{short}\s*(?:倍速?|[xX×])|[xX×]\s*(?:{full}|{short}))\s*$")
    try:
        for sel in [".vjs-playback-rate", "button:has-text('倍速')", "span:has-text('倍速')", "div:text('倍速')"]:
            btn = page.locator(sel)
            if btn.count() > 0:
                btn.first.click()
                page.wait_for_timeout(300)
                for tag in ("li", "div", "span"):
                    target = page.locator(tag).filter(has_text=option)
                    if target.count() > 0:
                        target.first.click()
                        break
                else:
                    try: btn.first.click()
                    except: pass
                break
    except: pass

    # ── 验证 ──
    page.wait_for_timeout(300)
    try:
        actual = page.evaluate("document.querySelector('video')?.playbackRate || 0")
        if abs(actual - speed) < 0.01:
            log.info("[倍速] 验证通过: x%.1f", actual)
        else:
            log.error("[倍速] 验证失败: 期望 x%.1f, 实际 x%.1f", speed, actual)
    except: pass


def click_play(page):
    """点击播放按钮恢复播放（兼容 video.js 播放器）"""
    # video.js 和智慧树自定义播放器的播放按钮选择器（按优先级排列）
    play_selectors = [
        # video.js 控制栏播放按钮
        ".vjs-play-control",
        "button.vjs-play",
        # video.js 大播放按钮（视频中央）
        ".vjs-big-play-button",
        # 智慧树自定义
        "button[class*='play']:not([class*='playback'])",
        "div[class*='play'][class*='btn']",
        "[class*='playBtn']",
        "[class*='video-play']",
        # 兜底：含 播放 文字的按钮
        "button:has-text('播放')",
    ]
    # 播放按钮是播放/暂停切换键，视频已在播放时再点会把它点停
    try:
        if page.evaluate("(() => { const v = document.querySelector('video'); return !!v && !v.paused; })()") is True:
            return
    except Exception:
        pass
    try:
        for sel in play_selectors:
            btn = page.locator(sel)
            for j in range(btn.count()):
                try:
                    el = btn.nth(j)
                    if el.is_visible():
                        el.click(timeout=3000)
                        log.info("[视频] 已点击播放按钮 (selector: %s)", sel)
                        return
                except Exception:
                    continue
        # 所有按钮都未命中 → JS 直调 video.play()
        video = page.locator("video")
        if video.count() > 0:
            # 不等待 play() 的结果：视频未加载时它永远不会返回，会卡死整个程序
            page.evaluate("() => { document.querySelector('video')?.play()?.catch(() => {}); }")
            log.info("[视频] 通过 JS 播放视频")
    except Exception as e:
        log.debug("点击播放失败: %s", e)

def get_video_info(page) -> dict:
    """获取视频播放信息"""
    return page.evaluate("""() => {
        const v = document.querySelector('video');
        if (!v) return null;
        return {
            currentTime: v.currentTime || 0,
            duration:    v.duration   || 0,
            ended:       v.ended,
            paused:      v.paused,
            rate:        v.playbackRate,
        };
    }""")


def _video_signature(page) -> dict | None:
    """获取用于对比的视频签名（进度/时长/源地址）"""
    try:
        return page.evaluate("""() => {
            const v = document.querySelector('video');
            if (!v) return null;
            return {
                time: v.currentTime || 0,
                dur:  v.duration   || 0,
                ended: v.ended,
                src:  v.currentSrc || v.src || '',
            };
        }""")
    except Exception:
        return None


def _video_changed(before: dict | None, after: dict | None) -> bool:
    """判断切换下一节后视频是否真的变化了"""
    if after is None:
        return False
    if before is None:
        return True
    if before.get("src") and after.get("src") and before["src"] != after["src"]:
        return True
    if before.get("dur") and after.get("dur") and abs(before["dur"] - after["dur"]) > 1:
        return True
    if after["time"] < before["time"] - 10:
        return True
    return False


def _wait_video_change(page, before, timeout: float = 3.0) -> bool:
    """轮询等待视频签名变化"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        runtime.checkpoint()
        page.wait_for_timeout(300)
        if _video_changed(before, _video_signature(page)):
            return True
    return False


def _click_first_visible(page, selector: str, timeout_ms: int = 3000) -> bool:
    """点击第一个可见的匹配元素"""
    try:
        loc = page.locator(selector)
        for i in range(loc.count()):
            el = loc.nth(i)
            try:
                if not el.is_visible():
                    continue
                el.click(timeout=timeout_ms)
                return True
            except Exception:
                continue
    except Exception as e:
        log.debug("[视频] 选择器 %s 查找异常: %s", selector, e)
    return False


def wait_video_ready(page, timeout: float = 8.0) -> bool:
    """轮询等待视频可播放"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        runtime.checkpoint()
        try:
            st = page.evaluate("""() => {
                const v = document.querySelector('video');
                if (!v) return null;
                return { rs: v.readyState, dur: v.duration || 0 };
            }""")
            if st and st.get("dur") and st.get("rs", 0) >= 3:
                return True
        except Exception:
            pass
        page.wait_for_timeout(250)
    return False


def _click_sidebar_after_active(page, skip_test: bool = False) -> bool:
    """展开并点击侧栏中当前激活小节之后的下一个视频节点。

    章末最后一个小节后面是章节测试，此时返回 False，交给 monitor 先做测试；
    普通小节或已折叠的下一章则展开并点击第一个视频叶子。
    """
    js = """(skipTest) => {
        const isVisible = (el) => {
            if (!el) return false;
            const style = window.getComputedStyle(el);
            return style.display !== 'none' && style.visibility !== 'hidden' && el.getClientRects().length > 0;
        };
        const hasText = (el) => Boolean(el && el.innerText && el.innerText.trim());
        const isTest = (el) => Boolean(el.closest('.test-box') || el.matches('.test-box'));
        const clickTarget = (el) =>
            el.querySelector('a, [class*="title"], [class*="name"], [class*="item"]') || el;
        const selectorFor = (el) => {
            const parts = [];
            while (el && el.nodeType === 1) {
                if (el.id) {
                    parts.unshift(`#${CSS.escape(el.id)}`);
                    break;
                }
                let index = 1;
                for (let sibling = el.previousElementSibling; sibling; sibling = sibling.previousElementSibling) {
                    if (sibling.tagName === el.tagName) index += 1;
                }
                parts.unshift(`${el.tagName.toLowerCase()}:nth-of-type(${index})`);
                el = el.parentElement;
            }
            return parts.join(' > ');
        };

        const activeSelectors = [
            '.chapter-item.current',
            '.section.active',
            '[class*="section"][class*="active"]',
            'li.active',
            '[class*="current"]',
            '.active',
        ];

        const leafSelector = '.test-box, .chapter-item, .chapter-content-second, [class*="leaf"], .section, li';
        const isLeaf = (el) => !el.querySelector(leafSelector);
        const findActive = (container) => {
            const matches = new Set();
            for (const selector of activeSelectors) {
                for (const el of container.querySelectorAll(selector)) {
                    if (isVisible(el)) matches.add(el);
                }
            }
            const activeMatches = Array.from(matches);
            return activeMatches.find((el) =>
                !activeMatches.some((other) => other !== el && el.contains(other))
            ) || null;
        };

        let root = document.body;
        let active = null;
        const firstTestBox = document.querySelector('.test-box');
        if (firstTestBox) {
            let p = firstTestBox.parentElement;
            for (let level = 0; level < 8 && p; level += 1) {
                const current = findActive(p);
                if (current && p.querySelectorAll(leafSelector).length >= 2) {
                    root = p;
                    active = current;
                    break;
                }
                p = p.parentElement;
            }
        }
        if (!active) active = findActive(root);
        if (!active) return false;

        const candidates = Array.from(root.querySelectorAll(leafSelector)).filter(isLeaf).filter((el) => {
            const after = active.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING;
            return after && !active.contains(el);
        }).filter(isVisible).filter(hasText);

        // 1) 有可见的后续叶子节点。
        for (const candidate of candidates) {
            if (isTest(candidate)) {
                if (!skipTest) return false;
                continue;
            }
            return { action: 'click', selector: selectorFor(clickTarget(candidate)) };
        }

        // 2) 没有可见叶子，可能下一章折叠：沿用容器/展开箭头逻辑。
        let scan = active;
        for (let level = 0; level < 6 && scan; level += 1) {
            const parent = scan.parentElement;
            if (!parent) break;
            const siblings = Array.from(parent.children);
            const index = siblings.indexOf(scan);
            for (let i = index + 1; i < siblings.length; i += 1) {
                const candidate = siblings[i];
                if (!isVisible(candidate) || !hasText(candidate)) continue;
                if (isTest(candidate)) {
                    if (!skipTest) return false;
                    continue;
                }

                const nestedBeforeClick = Array.from(candidate.querySelectorAll(leafSelector))
                    .filter((el) => !el.querySelector(leafSelector));
                if (skipTest && nestedBeforeClick.length > 0 && nestedBeforeClick.every(isTest)) {
                    continue;
                }

                const nestedCandidates = nestedBeforeClick
                    .filter(isVisible)
                    .filter(hasText);
                for (const nestedCandidate of nestedCandidates) {
                    if (isTest(nestedCandidate)) {
                        if (!skipTest) return false;
                        continue;
                    }
                    return {
                        action: 'click',
                        selector: selectorFor(clickTarget(nestedCandidate)),
                    };
                }

                if (skipTest && nestedCandidates.length > 0) continue;

                const expandIcon = candidate.querySelector(
                    '[class*="arrow"], [class*="expand"], [class*="collapse"], .el-tree-node__expand-icon'
                );
                if (expandIcon) {
                    return { action: 'expand', selector: selectorFor(expandIcon) };
                }
                return { action: 'click', selector: selectorFor(clickTarget(candidate)) };
            }
            scan = parent;
        }
        return false;
    }"""

    try:
        for _ in range(12):
            action = page.evaluate(js, skip_test)
            if not action:
                return False

            locator = page.locator(action["selector"])
            if locator.count() != 1:
                log.debug("[视频] 侧栏点击目标不唯一: %s", action["selector"])
                return False

            # Use Playwright's pointer click; the course does not reliably handle HTMLElement.click().
            locator.click(timeout=3000)
            if action["action"] != "expand":
                return True
            page.wait_for_timeout(800)
        log.debug("[视频] 展开侧栏层级过多，停止查找下一节")
        return False
    except Exception as e:
        log.debug("[视频] 侧栏下一节点切换失败: %s", e)
        return False




def switch_next_chapter(page, skip_test: bool = False) -> bool:
    """切换到下一小节"""
    log.info("[视频] 尝试切换下一小节...")
    before = _video_signature(page)

    candidates = [
        "button:has-text('下一节')",
        "span:has-text('下一节')",
        "div:text('下一节')",
        "[class*='nextBtn']",
        "[class*='btn-next']",
        ".vjs-next-btn",
        "[class*='next']:not([class*='prev'])",
    ]
    for sel in candidates:
        if _click_first_visible(page, sel):
            if _wait_video_change(page, before, timeout=3.0):
                log.info("[视频] 已切换下一节 (selector: %s)", sel)
                return True
            log.debug("[视频] 点击 %s 后视频未变化，尝试下一个入口", sel)

    # 测试完成后跳过不区分测试项的通用侧栏选择器。
    if skip_test:
        if _click_sidebar_after_active(page, skip_test=True) and _wait_video_change(
            page, before, timeout=8.0
        ):
            log.info("[视频] 已切换到测试后的下一节视频")
            return True
    else:
        sidebar_sels = [
            "[class*='section'][class*='active'] + [class*='section']",
            "[class*='current'] + *",
            ".active + li",
            "[class*='active'] + li",
        ]
        for sel in sidebar_sels:
            if _click_first_visible(page, sel, timeout_ms=2000):
                if _wait_video_change(page, before, timeout=3.0):
                    log.info("[视频] 已点击下一小节（侧栏, selector: %s）", sel)
                    return True

    # 侧栏按当前激活项顺序切换，避免依赖不稳定的“下一节”按钮。
    if not skip_test and _click_sidebar_after_active(page, skip_test=False):
        if _wait_video_change(page, before, timeout=8.0):
            log.info("[视频] 已切换下一节（侧栏当前项之后）")
            return True

    log.warning("[视频] 所有下一节入口均尝试失败")
    return False
