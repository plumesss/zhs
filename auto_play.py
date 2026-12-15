"""智慧树自动播放 - 主入口"""
import logging
from playwright.sync_api import sync_playwright

import config
import runtime
from browser import close_browser, launch_browser, wait_login
from player  import confirm_course, enter_course, set_speed, click_play, wait_video_ready
from quiz    import handle_all_popups
from monitor import monitor_and_advance

LEVEL_EMOJI = {
    "DEBUG":    "\U0001F50D",  # 🔍
    "INFO":     "\U0001F7E2",  # 🟢
    "WARNING":  "\U0001F7E1",  # 🟡
    "ERROR":    "\U0001F534",  # 🔴
    "CRITICAL": "\U0001F4A5",  # 💥
}


class EmojiFormatter(logging.Formatter):
    """把日志级别 [INFO] 等替换成对应的 emoji，输出更好看"""

    def format(self, record):
        record.level_emoji = LEVEL_EMOJI.get(record.levelname, "\U0001F539")  # 默认 🔹
        return super().format(record)


_handler = logging.StreamHandler()
_handler.setFormatter(EmojiFormatter(
    fmt="%(asctime)s %(level_emoji)s %(message)s",
    datefmt="%H:%M:%S",
))

logging.basicConfig(
    level=logging.INFO,
    handlers=[_handler],
)
log = logging.getLogger("zhihuishu")


def main(settings=None):
    settings = settings or config
    pw = sync_playwright().start()
    browser = None
    try:
        browser, context, page = launch_browser(pw, settings)
        if runtime.current() is not None:
            runtime.current().page = page
        runtime.checkpoint()
        # 1. 打开登录页
        log.info("▶️ 打开智慧树登录页...")
        page.goto(settings.LOGIN_URL, wait_until="domcontentloaded", timeout=30000)

        # 2. 等待用户登录
        wait_login(page)
        runtime.checkpoint()

        # 3. 进入课程
        if not enter_course(page, settings.COURSE_NAME):
            log.error("❌ 无法进入课程，请检查课程名称是否正确")
            raise RuntimeError('没有找到课程，请检查课程名称和登录状态。')

        confirm_course(page, settings.COURSE_NAME)

        from playback_session import choose_start
        lesson_session = choose_start(page, settings)

        # 4. 等待视频加载
        log.info("▶️ 等待视频加载...")
        page.wait_for_selector("video", timeout=30000)
        wait_video_ready(page)

        # 5. 关闭进入课程后的初始弹窗（课程提示、课程提醒公众号绑定等）
        #    课程提醒弹窗通过点击 X 关闭按钮关闭
        log.info("▶️ 检查并关闭初始弹窗...")
        popup_found = False
        for round_i in range(5):
            if not handle_all_popups(
                page,
                settings.QUIZ_DEFAULT_ANSWER,
                settings.QUIZ_AUTO_ANSWER,
            ):
                break
            log.info("🚀 第 %d 轮弹窗已处理", round_i + 1)
            popup_found = True
            page.wait_for_timeout(800)
        if popup_found:
            log.info("▶️ 初始弹窗已全部关闭，恢复视频播放...")
            page.wait_for_timeout(1000)
            click_play(page)
        log.info("▶️ 初始弹窗处理完毕")

        # 6. 设置倍速 & 播放
        runtime.checkpoint()
        set_speed(page, settings.SPEED)
        click_play(page)

        # 7. 循环监控（视频进度 + 倍速保持 + 弹窗作答 + 自动切集）
        monitor_and_advance(
            page, context,
            speed=settings.SPEED,
            poll_interval=settings.POLL_INTERVAL,
            auto_answer=settings.QUIZ_AUTO_ANSWER,
            default_answer=settings.QUIZ_DEFAULT_ANSWER,
            switch_at_progress=settings.SWITCH_AT_PROGRESS,
            lesson_session=lesson_session,
        )

    except KeyboardInterrupt:
        log.info("▶️ 用户中断脚本")
    finally:
        try:
            if browser is not None:
                close_browser(browser)
        finally:
            pw.stop()


if __name__ == "__main__":
    main()
