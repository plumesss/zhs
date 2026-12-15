# 知课 · Windows / Mac 课程助手

基于 [smograin/zhs](https://github.com/smograin/zhs) 的修复版本。本仓库移除了 DeepSeek 网页交互及相关代码，保留原来的 Edge 浏览器、手动登录、配置文件和本地题库流程。

## 桌面应用（推荐）

当前体验版：**[v0.3.2](https://github.com/plumesss/zhs/releases/tag/v0.3.2)**。下载与你的电脑匹配的安装包，无需安装 Python；使用前需安装 [Microsoft Edge](https://www.microsoft.com/edge/download)。

| 电脑 | 下载 v0.3.2 | 打开方式 |
| --- | --- | --- |
| Windows 10 / 11，Intel 或 AMD 64 位 | [Windows-x64.zip](https://github.com/plumesss/zhs/releases/download/v0.3.2/Zhike-0.3.2-Windows-x64.zip) | 完整解压，打开 Zhike 文件夹中的 Zhike.exe，保留 _internal 文件夹 |
| Mac，Apple Silicon（M 系列），macOS 14+ | [macOS-arm64.dmg](https://github.com/plumesss/zhs/releases/download/v0.3.2/Zhike-0.3.2-macOS-arm64.dmg) | 打开 DMG，将知课拖到 Applications |
| Mac，Intel，macOS 14+ | [macOS-x64.dmg](https://github.com/plumesss/zhs/releases/download/v0.3.2/Zhike-0.3.2-macOS-x64.dmg) | 打开 DMG，将知课拖到 Applications |

GitHub 的 **Code → Download ZIP 是源码**；普通使用请下载上面的应用包。Windows ARM 和 32 位 Windows 暂无专用包。详细说明见 [桌面版说明](DESKTOP_APP.md)。应用未购买发布者签名或 Apple 公证，系统可能提示无法验证发布者。

### 主要功能与使用步骤

1. 填写课程名称，选择倍速及是否自动处理答题，点击“连接课程，选择起点”。
2. 在打开的 Edge 中手动登录，再回到知课点击“已登录，继续”。
3. 在当前课程目录中按章节浏览或搜索小节，选择起始小节，预览后续播放顺序。
4. 选择“从这里连续播放”或“只播放这一节”，确认后播放。单节模式结束后不自动处理后面的章节测试。
5. 下次打开同一课程，可点击“继续上次播放”；登录后核对最新目录、定位上次小节，再确认播放。

暂停、停止、进度、人工操作提醒和日志导出均在应用中处理。课程设置和上次打开的小节保存在本机，不保存账号密码；每次运行仍需登录。续播不保存精确秒数，也不代表平台确认完成。

### 界面预览

以下为实际 Mac 应用使用本地模拟课程时的截图，不是真实智慧树课程或完成记录。Windows 提供相同功能，控件外观随系统略有区别。

![知课学习工作台](docs/images/desktop-preview.webp)

![选择起始小节与播放方式](docs/images/catalog-preview.webp)

v0.3.2 新安装和命令行默认采用 1.0 倍速；已有的倍速设置会保留，请在界面确认 1.0 × 后再观察课程进度。倍速是否为进度不足的原因，仍需以平台实际记录验证。

### v0.3.2 更新

- 新安装和命令行默认倍速改为 1.0；已有保存的倍速需在界面确认。

### v0.3.1 更新

- 增加目录搜索、起始小节选择、播放顺序预览及连续 / 单节模式。
- 按课程记录上次打开的小节，续播前核对课程及目录；失效记录要求重新选择。
- 目录重排时按小节身份重新定位，避免使用旧位置；平台自动切换后避免重复跳节。
- 等待新视频加载，避免把上一节的结束状态误用于下一节。

## 命令行源码下载与运行

需要 Python 3.10 或更新版本，以及已安装的 [Microsoft Edge](https://www.microsoft.com/edge/download)。程序会打开可见的浏览器窗口，不能仅通过打开 GitHub 网页运行。

1. 点击本仓库的 **Code → Download ZIP**，完整解压；或克隆仓库：

   ```sh
   git clone https://github.com/plumesss/zhs.git
   cd zhs
   ```

2. 创建独立环境并安装依赖。

   macOS / Linux：

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

   Windows PowerShell：

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. 编辑 `config.py`，把 `COURSE_NAME` 改成自己的课程名称并保存。
4. 运行程序。macOS / Linux 在已激活环境的终端执行：

   ```sh
   python auto_play.py
   ```

   Windows PowerShell 执行：

   ```powershell
   .\.venv\Scripts\python.exe auto_play.py
   ```

5. 在打开的 Edge 中手动登录智慧树，登录完成后回到终端输入 `Y` 并回车。按 `Ctrl+C` 可停止程序。

程序使用本机 Edge，自动检测系统或用户安装位置；找不到时使用 Playwright 的 Edge 通道（`channel="msedge"`），没有更改为其他浏览器，也没有增加登录态持久化。每次运行需要按上述流程登录。

## 配置

| 配置项 | 默认值 | 作用 |
| --- | --- | --- |
| `COURSE_NAME` | `运动安全与健康` | 课程名称，模糊匹配；使用前请修改 |
| `SPEED` | `1.0` | 期望播放倍速 |
| `POLL_INTERVAL` | `1` | 播放状态检查间隔，单位秒 |
| `SWITCH_AT_PROGRESS` | `100` | 切换进度阈值；播放器报告结束或距结尾不足约 0.5 秒也会尝试切换 |
| `QUIZ_AUTO_ANSWER` | `True` | 是否自动处理答题；设为 `False` 等待人工操作 |
| `QUIZ_DEFAULT_ANSWER` | `A` | 随堂弹窗题的默认选项，不保证正确 |
| `HEADLESS` | `False` | 显示浏览器，便于手动登录和操作 |

## 已修复的代码问题

- 移除 DeepSeek 模块、网页登录和调用链，以及未使用的 `sha3.wasm`。
- 默认切换阈值由 80% 改为 100%；避免正在播放时被重复点击暂停，支持从 0 秒暂停恢复。
- 收紧倍速和下一节按钮的部分选择器；播放器重置倍速后重新设置。
- 普通 ERROR 日志不再直接结束整个程序。
- 将 `python-docx` 改为按需导入，正常读取 JSON 题库不再需要该依赖。
- 延长章节测试接口和题目渲染等待；接口有题但页面没有题目时重试。
- 测试未答全时不自动提交；题库未命中或没有找到提交按钮时保留页面，等待人工完成后回车。
- 本地题库题干相似度阈值由 0.4 提高到 0.8；使用标准库解码 HTML 实体。
- 手动答题模式等待弹窗消失，避免反复点击播放干扰。
- 视频状态读取出现短暂异常时重试；视频结束且连续 5 轮切换失败时停止监控。

## 题库与人工操作

章节测试使用 `answer_bank.json`，目前仅含“运动安全与健康”的 90 道题，不保证适用于其他课程。选项按内容映射，题目未命中时停止自动作答，并等待你手动完成和提交。留意终端提示，操作完成后再按回车。

随堂弹窗题使用配置中的默认选项，不调用 AI。若需人工答题，将 `QUIZ_AUTO_ANSWER` 改为 `False`。

仅从 `answer.docx` 重新生成题库时需要额外安装 `python-docx`；正常运行无需安装：

```sh
python -m pip install python-docx
```

## 验证与已知限制

回归测试：

```sh
python -m unittest discover -s tests -v
```

v0.3.2 的 47 项回归测试已通过，涵盖播放、答题、目录选择、续播、桌面控制和两端 Edge 路径检测。Windows 与 Intel Mac 在 GitHub Actions 原生构建并通过打包自检，Apple Silicon Mac 在本机原生构建并通过打包自检；尚未使用真实账号登录智慧树验证。

- 桌面目录模式会核对当前小节，避免平台自动切集后重复跳转；尚未登录真实平台验证。命令行和手动入口仍使用原切集方式，首次运行请观察前几节。
- 桌面版可选择起点并续播上次小节，但没有依据平台完成标记确认学习完成，也不会自动定位首个未完成小节。续播不保存精确秒数，请核对平台实际记录。
- **播放到目录末尾不代表整门课程进度达到 100%。** 当前没有逐节确认平台完成状态，也不会自动补播未完成小节；“距视频结尾不足 0.5 秒”仍可能触发切换。此项尚未修复，不能把配置中的 100% 当成平台完成保证。
- 部分侧栏选择器仍依赖现有页面结构，站点改版后可能失效。连续切换失败也可能表示页面结构变化，并不一定是课程结束。
- 未捕获到接口和页面题目时，现有逻辑仍可能将测试视为已完成；提交按钮被点击后也没有可靠的服务器成功确认。请人工核对测试状态。
- 题库匹配尚未校验题型；相似度门槛不能保证答案正确。

## 常见问题

- **找不到 Edge**：先安装或更新 Microsoft Edge。安装 Playwright 自带 Chromium 不会替代代码指定的 Edge。
- **找不到课程**：检查课程名称及登录状态；网站页面变化也可能影响定位。
- **程序停着不动**：查看终端是否正在等待登录确认或手动完成测试；按提示操作。
- **整门课程进度不足 100%**：先在智慧树目录中查看是否仍有未完成视频；若视频全部完成，再按该课程规则核对章节测试等其他要求。应用目前不读取或保证平台总进度。
- **依赖安装失败**：检查终端中的网络或 Python 版本错误，处理后重新执行安装命令。

## 源码目录

默认分支为 [`main`](https://github.com/plumesss/zhs/tree/main)，GitHub 的 tree/main 页面展示该分支的文件。安装包放在 Releases，未混入源码目录。

```text
.github/workflows/desktop.yml  Windows / Mac 原生构建与发布
desktop.py                    桌面主窗口及后台工作线程
desktop_catalog.py            起始小节选择窗口
course_catalog.py             目录读取与小节定位
playback_session.py           单节 / 连续播放及续播核对
runtime.py                    暂停、停止与人工操作通信
auto_play.py                  命令行及播放流程入口
browser.py                    Edge 启动与登录等待
player.py / monitor.py        播放器操作与切课监控
quiz.py / exam.py             随堂弹窗与章节测试
answer_bank.py / answer_bank.json  本地题库读取与匹配
config.py                     命令行默认配置
platform_support.py           应用版本与 Edge 路径检测
assets/                       界面资源及本地课程夹具
docs/images/                  应用界面截图
scripts/                      原生构建、打包与发布脚本
tests/                        回归和本地浏览器测试
DESKTOP_APP.md                 桌面版使用及打包说明
```

请遵守课程平台和所在学校的使用规定，实际学习完成情况以平台记录为准。
