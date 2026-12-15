"""智慧树自动播放 - 配置文件"""

# ═══════════════ 课程与播放 ═══════════════
COURSE_NAME   = "运动安全与健康"   # 课程名称（模糊匹配）
SPEED         = 1.0                # 播放倍速（1 / 1.25 / 1.5 / 2）
POLL_INTERVAL = 1                  # 检测播放进度间隔（秒）
SWITCH_AT_PROGRESS = 100            # 达到该进度时处理下一项：测试则答题，否则切换视频（0-100）

# ═══════════════ 页面地址 ═══════════════
LOGIN_URL     = "https://onlineweb.zhihuishu.com/onlinestuh5"

# ═══════════════ 弹窗题目 ═══════════════
QUIZ_AUTO_ANSWER    = True         # 是否自动作答（False=暂停等手动）
QUIZ_DEFAULT_ANSWER = "A"          # 默认选择答案

# ═══════════════ 浏览器 ═══════════════
HEADLESS = False                   # False = 可见浏览器
VIEWPORT = {"width": 1280, "height": 800}
