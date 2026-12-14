# 知课 · Windows / Mac 课程助手

基于 [smograin/zhs](https://github.com/smograin/zhs) 的修复版本。本仓库移除了 DeepSeek 网页交互及相关代码，保留原来的 Edge 浏览器、手动登录、配置文件和本地题库流程。

## 桌面应用（推荐）

从 [Releases](https://github.com/plumesss/zhs/releases) 下载 Windows x64 ZIP 或 Mac 对应芯片的 DMG。无需安装 Python，需安装本机 Edge。填写课程并手动登录后，可按章节或搜索选择起始小节，预览播放顺序，选择连续播放或只播这一节；应用按课程保存上次打开的小节，下次可“继续上次播放”。暂停、停止、进度和提醒均在应用中处理。

Windows 请完整解压再运行 Zhike.exe，不能只复制一个 exe。Mac 分为 Apple Silicon 和 Intel 两种包。详细使用、构建及测试说明见 [桌面版说明](DESKTOP_APP.md)。应用未购买发布者签名或 Apple 公证。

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
| `SPEED` | `1.5` | 期望播放倍速 |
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

回归测试涵盖播放、答题、桌面控制和两端 Edge 路径检测。GitHub Actions 分别构建 Windows 和 Mac，并对打包程序运行本地视频夹具检查；尚未使用真实账号登录智慧树验证。

- 桌面目录模式会核对当前小节，避免平台自动切集后重复跳转；尚未登录真实平台验证。命令行和手动入口仍使用原切集方式，首次运行请观察前几节。
- 桌面版可选择起点并续播上次小节，但没有依据平台完成标记确认学习完成，也不会自动定位首个未完成小节。续播不保存精确秒数，请核对平台实际记录。
- 部分侧栏选择器仍依赖现有页面结构，站点改版后可能失效。连续切换失败也可能表示页面结构变化，并不一定是课程结束。
- 未捕获到接口和页面题目时，现有逻辑仍可能将测试视为已完成；提交按钮被点击后也没有可靠的服务器成功确认。请人工核对测试状态。
- 题库匹配尚未校验题型；相似度门槛不能保证答案正确。

## 常见问题

- **找不到 Edge**：先安装或更新 Microsoft Edge。安装 Playwright 自带 Chromium 不会替代代码指定的 Edge。
- **找不到课程**：检查课程名称及登录状态；网站页面变化也可能影响定位。
- **程序停着不动**：查看终端是否正在等待登录确认或手动完成测试；按提示操作。
- **依赖安装失败**：检查终端中的网络或 Python 版本错误，处理后重新执行安装命令。

请遵守课程平台和所在学校的使用规定，实际学习完成情况以平台记录为准。
