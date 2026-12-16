# 知课 · Windows / Mac 桌面版

一套界面和播放逻辑，同时提供 Windows 和 Mac 应用。打包版内置 Python 及依赖；使用前需安装 [Microsoft Edge](https://www.microsoft.com/edge/download)。

## 下载与打开

当前体验版为 [v0.4.0](https://github.com/plumesss/zhs/releases/tag/v0.4.0)，各系统直接下载入口见 [README](README.md)。GitHub 的 Code → Download ZIP 是源码，不是安装包。

| 电脑 | 下载文件 | 打开方式 |
| --- | --- | --- |
| Windows 10 / 11，Intel 或 AMD 64 位 | Windows-x64.zip | 完整解压，打开 Zhike 文件夹中的 Zhike.exe；保留旁边的 _internal 文件夹 |
| Mac，Apple Silicon（M 系列） | macOS-arm64.dmg | 打开 DMG，将知课拖到 Applications |
| Mac，Intel 芯片 | macOS-x64.dmg | 打开 DMG，将知课拖到 Applications |

v0.4.0 提供 Windows x64、Mac arm64 和 Mac x64 三种安装包。Mac 最低 macOS 14。Windows ARM、32 位 Windows 未提供专用包。版本未购买 Windows 代码签名或 Apple Developer ID 签名与公证，系统可能提示无法验证发布者。Mac 如被拦截，可在“系统设置 → 隐私与安全性”中查看对该应用的提示；公司管理设备需按管理员规定处理。

## 使用

1. 填写课程名称，选择倍速及是否自动处理答题。当前源码默认 1.0 倍速；已有保存设置请在界面确认 1.0 ×，再观察平台完成度。
2. 点击“连接课程，选择起点”，在打开的 Edge 中手动登录智慧树。
3. 看到课程列表后自动继续，也可以点击“已登录，继续”。打开的课程与填写的名称不符时会提醒：换到正确课程后自动继续，或点击继续使用当前课程。应用读取当前课程目录，等待选择时暂停视频。
4. 按章节浏览或搜索小节标题，选择起点，查看接下来的播放顺序。
5. 选择“从这里连续播放”或“只播放这一节”，点击“确认并播放”。单节模式在本节结束后停止，不自动处理后面的章节测试。
6. 下次打开同一课程，可点击“继续上次播放”。登录后应用核对最新目录、定位上次的小节，确认后继续。
7. 需要人工答题时，在浏览器中完成并提交，然后关闭考试页或点击应用中的继续按钮。
8. 暂停、继续、停止均在窗口中操作。停止或关闭应用会关闭本轮创建的浏览器，不影响原有 Edge 窗口。

课程名称、倍速、答题开关和各课程上次打开的小节保存在本机。Mac 使用系统偏好设置，Windows 使用当前用户的注册表设置；知课不读取账号密码。登录状态由 Edge 保存在知课专用的配置目录（Mac：`~/Library/Application Support/Zhike/Edge`，Windows：`%LOCALAPPDATA%\Zhike\Edge`），通常不必每次重登；在公用电脑上使用后请删除该目录。续播只记录小节，不记录精确秒数，不代表该节已经学完；播放秒数由网站自身决定。运行记录自动保存在同一位置的 `Logs` 文件夹（总量约 4 MB 封顶），可从“使用说明”中打开，也可自行导出。

每节播完后核对平台的完成图标或进度百分比：没有完成时先刷新页面再核对，仍未完成则从头重播，最多 2 次；还是没有完成的小节会在本轮结束时列出。页面没有可识别的标记时只提示一次，不重播。

目录变化、旧小节被删除或无法唯一识别时，应用要求重新选择，不按旧序号跳转。有课程编号时同时核对课程编号，否则按课程名称区分记录；同名课程请核对浏览器。未能识别目录时，可先在 Edge 展开目录再点“刷新目录”；也可在浏览器手动选择视频，使用“使用浏览器当前视频（连续播放）”继续，手动入口不提供本次小节记录或单节播放。

## 从源码运行与打包

需要 Python 3.14（打包推荐版本）、Edge，以及对应系统。在项目目录执行：

    python -m pip install -r requirements-desktop.txt
    python desktop.py

构建依赖与原生打包：

    python -m pip install -r requirements-build.txt

Windows：

    python scripts/build_windows.py

Mac（在目标芯片的 Mac 上构建）：

    python scripts/build_macos.py

生成 Windows 的 dist/Zhike/Zhike.exe 或 Mac 的 dist/知课.app 后，运行以下命令生成 ZIP / DMG：

    python scripts/package_app.py

输出在 release/。不能在 Mac 上直接生成 Windows exe；GitHub Actions 的 Desktop apps 工作流分别在原生 Windows、Apple Silicon Mac、Intel Mac 上构建和验证。日常 push 只上传 Actions 产物；手动运行工作流并勾选 publish，各平台通过自检后分别上传预览包到 Releases；某个平台排队不会阻挡其他下载。

## 验证与限制

    python -m unittest discover -s tests -v

包含本地 Edge 的目录读取、折叠与延迟加载、起点选择、目录重排和重复标题、平台自动切集、单节停止、旧记录失效，以及登录确认、暂停、恢复、停止关闭和 Windows/Mac Edge 安装位置检测。打包程序支持 --self-check 输出目录，生成目录选择、刷新、保存后重开续播、暂停恢复和停止的测试结果 JSON，以及实际界面截图。

测试不连接真实课程。仍需登录后核对实际平台进度；目录选择模式会检查当前小节，避免平台自动切集后再跳一节；真实站点行为和手动入口仍需核对。完成标记的识别依据公开的课程页结构，尚未在真实账号下验证；测试加载和提交结果也需要人工核对。本地题库仅含“运动安全与健康”90 题，随堂题默认选 A，自动答案可能不正确。不保证无人值守完成课程。

播放完整个目录不能保证整门课程显示 100%，请在平台核对未完成小节和课程其他要求。
