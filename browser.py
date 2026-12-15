"""智慧树自动播放 - 浏览器启动与登录"""
import logging, subprocess, time
from playwright.sync_api import sync_playwright
import runtime
from platform_support import edge_executable, edge_launch_options, edge_profile

log = logging.getLogger("zhihuishu")

_process = None  # 本轮启动的 Edge 进程


def _endpoint(profile):
    """读取 Edge 写在配置目录里的本机连接地址；没有则返回 None"""
    try:
        port, path = (profile / 'DevToolsActivePort').read_text().split()[:2]
        return f'ws://127.0.0.1:{int(port)}{path}'
    except (OSError, ValueError):
        return None


def _connect(pw, endpoint):
    browser = pw.chromium.connect_over_cdp(endpoint, timeout=10000)
    context = browser.contexts[0]
    page = context.pages[0] if context.pages else context.new_page()
    return browser, context, page


def launch_browser(pw: sync_playwright, config):
    """打开本机 Edge 的普通窗口并连接，返回 (browser, context, page_zhihuishu)

    使用知课专用的配置目录，缓存和登录状态会保留；不影响用户平时用的 Edge。
    """
    global _process
    executable = edge_executable()
    if executable is None:
        # 不在常见安装位置，交给 Playwright 查找
        browser = pw.chromium.launch(**edge_launch_options(), headless=config.HEADLESS)
        context = browser.new_context(no_viewport=True)
        return browser, context, context.new_page()

    profile = edge_profile()
    profile.mkdir(parents=True, exist_ok=True)
    port_file = profile / 'DevToolsActivePort'

    # 上次异常退出时窗口可能还开着：直接接上，不重复打开
    endpoint = _endpoint(profile)
    if endpoint:
        try:
            result = _connect(pw, endpoint)
            log.info("[浏览器] 已接上仍在运行的 Edge 窗口")
            return result
        except Exception:
            port_file.unlink(missing_ok=True)

    command = [
        executable,
        '--remote-debugging-port=0',  # 仅本机可连，端口由 Edge 随机选择
        f'--user-data-dir={profile}',
        '--no-first-run',
        '--no-default-browser-check',
        # 窗口被挡住或切到考试标签页时，视频页不降速
        '--disable-background-timer-throttling',
        '--disable-backgrounding-occluded-windows',
        '--disable-renderer-backgrounding',
    ]
    if config.HEADLESS:
        command.append('--headless=new')
    _process = subprocess.Popen(
        command + ['about:blank'],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 30
        while time.time() < deadline:
            runtime.checkpoint()
            endpoint = _endpoint(profile)
            if endpoint:
                return _connect(pw, endpoint)
            time.sleep(0.1)
        raise RuntimeError('Edge 没有正常启动，请关闭知课打开的 Edge 窗口后重试。')
    except BaseException:
        _process.terminate()
        raise


def close_browser(browser):
    """让 Edge 正常退出（把登录状态写入磁盘），并等它真正结束"""
    global _process
    try:
        browser.new_browser_cdp_session().send('Browser.close')
    except Exception:
        pass  # 连接会随浏览器一起断开
    try:
        browser.close()
    except Exception:
        pass
    process, _process = _process, None
    if process is not None:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()


def wait_login(page_zhihuishu):
    """等待用户登录：桌面版看到课程列表就自动继续，命令行在终端输入 Y"""
    if runtime.current() is not None:
        runtime.request_user(
            '请在 Edge 中完成智慧树登录。看到课程列表后会自动继续，也可以点击“已登录，继续”。', 'login',
            done=lambda: page_zhihuishu.locator('.courseName').first.is_visible())
        return
    log.info("[登录] 请在浏览器中手动登录 智慧树")
    log.info("[登录] 登录成功后，在终端输入 Y 并回车继续...")
    while True:
        try:
            answer = input("").strip().upper()
        except EOFError:
            time.sleep(3)
            continue
        if answer == "Y":
            log.info("[登录] 用户确认登录成功，继续执行")
            return
        log.info("[登录] 请输入 Y 确认登录")
