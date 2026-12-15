"""智慧树自动播放 - 监控循环（视频进度 + 弹窗处理）"""
import time, logging
import runtime
from course_catalog import on_test
from quiz import handle_all_popups
from exam import handle_chapter_test, is_exam_page, next_item_is_test
from player import click_play, get_video_info, set_speed, switch_next_chapter, wait_video_ready

log = logging.getLogger("zhihuishu")


def resume_playback(page, max_wait: float = 5.0) -> bool:
    """尽快恢复播放：立即点击播放，之后每 300ms 确认一次，未恢复则重试"""
    click_play(page)
    deadline = time.time() + max_wait
    while time.time() < deadline:
        runtime.checkpoint()
        page.wait_for_timeout(300)
        try:
            if not page.evaluate("document.querySelector('video')?.paused ?? true"):
                return True
        except Exception:
            pass
        click_play(page)
    log.warning("[视频] 视频仍未恢复播放")
    return False


def monitor_and_advance(
    page,
    context,
    speed: float,
    poll_interval: float = 1.0,
    auto_answer: bool = True,
    default_answer: str = "A",
    switch_at_progress: float = 80.0,
    lesson_session=None,
):
    """
    主监控循环:
    - 每 poll_interval 秒检测视频播放进度
    - 检测弹窗题目并自动作答（弹窗用默认答案）
    - 章节测试用本地题库作答
    - 播放进度达到 switch_at_progress（默认 80%）时检查下一项：测试则先完成测试，否则切换视频

    参数:
        page:     智慧树视频页面
        context:  浏览器 context（用于捕获测试新标签页）
    """

    episode = 1
    last_log_second = -1
    switch_failures = 0  # 视频播完后连续切换失败的轮数
    test_failures = 0  # 同一个章节测试连续打开失败的次数

    def take_test(already_open=False):
        """处理当前小节后面的测试；连续 3 次打不开就交给用户，不无限重试"""
        nonlocal test_failures
        entry = lesson_session.next_test() if lesson_session is not None and not already_open else None
        extra = {'already_open': True} if already_open else {'entry': entry} if entry is not None else {}
        if handle_chapter_test(
            page, context,
            default_answer=default_answer,
            auto_answer=auto_answer,
            **extra,
        ):
            test_failures = 0
            return True
        test_failures += 1
        if test_failures < 3:
            log.warning("[测试] 章节测试没有正常打开，第 %d 次重试...", test_failures)
            return False
        test_failures = 0
        runtime.request_user("章节测试多次没有正常打开。请在 Edge 中手动完成（或决定跳过），然后继续播放下一节。")
        return True

    def test_follows():
        """下一项是否为测试。有目录会话时按小节身份判断，标记被测试占用也不会误判"""
        if lesson_session is None:
            return next_item_is_test(page)
        return lesson_session.next_test() is not None or (not on_test(page) and next_item_is_test(page))

    while True:
        time.sleep(poll_interval)
        runtime.checkpoint()

        # Observe before sampling the video: an old ended sample must never
        # be paired with a newly active lesson and cause a second advance.
        if lesson_session is not None and not lesson_session.observe():
            return

        # ── 弹窗检测（最高优先级，视频暂停等弹窗关闭）──
        popup_handled = handle_all_popups(
            page,
            default_answer,
            auto_answer,
        )
        if popup_handled:
            log.info("[监控] 弹窗已处理，等待页面稳定后恢复播放...")
            page.wait_for_timeout(1500)
            resume_playback(page)

        # ── 获取视频信息 ──
        try:
            info = get_video_info(page)
        except Exception as e:
            if page.is_closed():
                raise
            # 页面跳转瞬间读取会失败，下一轮再读
            log.warning("[监控] 读取视频状态失败，稍后重试: %s", e)
            continue
        if info is None:
            if lesson_session is not None and lesson_session.mode == 'single':
                from course_catalog import pause_video
                pause_video(page)
                runtime.notify('notice', message='当前视频页面已离开，单节播放停止。')
                return
            # 没有视频 → 可能已进入测试页面
            if is_exam_page(page):
                log.info("[监控] 检测到测试页面，开始处理...")
                if not take_test(already_open=True):
                    continue
                if lesson_session is not None:
                    lesson_session.return_to_course()
                    if not lesson_session.advance(after_test=True):
                        return
                    set_speed(page, speed)
                    resume_playback(page, max_wait=1.5)
                    continue
                # 测试完成后恢复视频
                page.wait_for_timeout(2000)
                for retry in range(3):
                    if switch_next_chapter(page):
                        episode += 1
                        try:
                            page.wait_for_selector("video", timeout=10000)
                        except Exception:
                            pass
                        wait_video_ready(page, timeout=8.0)
                        set_speed(page, speed)
                        resume_playback(page, max_wait=1.5)
                        last_log_second = -1
                        break
                    page.wait_for_timeout(2000)
                continue
            log.debug("未检测到 video 元素")
            continue

        cur = info["currentTime"]
        dur = info["duration"]
        ended = info["ended"]
        paused = info["paused"]
        sec = int(cur)
        runtime.notify('progress', current=cur, duration=dur, episode=episode, paused=paused)

        # ── 倍速保持（播放器重置倍速后重新设置）──
        rate = info.get("rate")
        if rate and abs(rate - speed) > 0.01:
            log.info("[倍速] 倍速变为 x%.2f，重新设置", rate)
            set_speed(page, speed)

        # ── 进度日志（每 15 秒）──
        if sec % 15 == 0 and sec != last_log_second and dur > 0:
            pct = cur / dur * 100
            status = "暂停" if paused else "播放中"
            log.info(
                "[视频] 第%d集  %d/%ds (%.1f%%) %s",
                episode,
                sec,
                int(dur),
                pct,
                status,
            )
            last_log_second = sec

        # ── 暂停恢复（非弹窗导致的暂停）──
        near_end = dur > 0 and cur >= dur - 0.5
        if paused and not ended and not near_end:
            # 先再检查一次弹窗
            if handle_all_popups(
                page,
                default_answer,
                auto_answer,
            ):
                log.info("[监控] 暂停时检测到弹窗，已处理，恢复播放...")
                page.wait_for_timeout(1000)
                resume_playback(page)
            else:
                click_play(page)

        # ── 是否播放结束 ──
        is_finished = bool(ended) or (dur > 0 and cur >= dur - 0.5)
        progress_pct = (cur / dur * 100) if dur > 0 else 0

        # ── 播完后核对平台完成标记，没完成则重播本节 ──
        if lesson_session is not None:
            lesson_session.near_end = is_finished or (dur > 0 and dur - cur <= 10)
            if is_finished and not lesson_session.settle():
                last_log_second = -1
                continue

        need_switch = False
        skip_test = False

        if is_finished and lesson_session is not None and lesson_session.mode == 'single':
            from course_catalog import pause_video
            pause_video(page)
            runtime.notify('notice', message='所选小节播放结束，已停止。')
            return

        if is_finished:
            log.info("[视频] 第 %d 集播放完毕", episode)
            # 只有当前这一节的下一项是测试时才做测试，避免每节结束都误做。
            if test_follows():
                log.info("[监控] 检测到章末测试，先完成测试...")
                if not take_test():
                    continue
                log.info("[监控] 章节测试已完成，准备进入下一章...")
                page.wait_for_timeout(500)
                skip_test = True
            need_switch = True
        elif dur > 0 and progress_pct >= switch_at_progress and not (lesson_session is not None and lesson_session.mode == 'single'):
            next_is_test = test_follows()
            log.info(
                "[监控] 第 %d 集进度 %.1f%%，下一项是否测试: %s",
                episode,
                progress_pct,
                next_is_test,
            )
            if next_is_test:
                log.info("[监控] 下一项是章节测试，先完成测试...")
                if not take_test():
                    continue
                log.info("[监控] 章节测试已完成，准备进入下一章...")
                page.wait_for_timeout(500)
                skip_test = True
                need_switch = True
            else:
                log.info(
                    "[视频] 第 %d 集播放进度 %.1f%% 已达 %.0f%%，切换下一集...",
                    episode,
                    progress_pct,
                    switch_at_progress,
                )
                need_switch = True

        if not need_switch:
            continue

        # ── 切换到下一节/下一章第一个视频（测试后跳过测试节点）──
        if lesson_session is not None:
            if skip_test and is_exam_page(page):
                lesson_session.return_to_course()
            if not lesson_session.advance(after_test=skip_test):
                log.info('[视频] 已到目录末尾，本轮结束')
                return
            wait_video_ready(page)
            set_speed(page, speed)
            resume_playback(page, max_wait=1.5)
            episode += 1
            last_log_second = -1
            continue

        ok = False
        for attempt in range(3):
            if switch_next_chapter(page, skip_test=skip_test):
                ok = True
                break
            log.info("[监控] 第 %d 次切换失败，先处理弹窗再重试...", attempt + 1)
            handle_all_popups(
                page,
                default_answer,
                auto_answer,
            )
            page.wait_for_timeout(2000)

        if not ok:
            if is_finished:
                switch_failures += 1
                if switch_failures >= 5:
                    log.warning("[视频] 视频已播完且连续 %d 轮找不到下一节，可能已是最后一节，停止监控", switch_failures)
                    return
            log.warning("[视频] 暂时无法切换下一集，继续监控重试...")
            continue

        switch_failures = 0
        episode += 1
        try:
            page.wait_for_selector("video", timeout=10000)
        except Exception:
            pass
        wait_video_ready(page, timeout=8.0)

        for _ in range(5):
            if not handle_all_popups(
                page,
                default_answer,
                auto_answer,
            ):
                break
            page.wait_for_timeout(300)

        set_speed(page, speed)
        resume_playback(page, max_wait=1.5)
        last_log_second = -1
        continue
