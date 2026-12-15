// Called only after the native app passes tests and packaging in GitHub Actions.
module.exports = async ({github, context}) => {
  const fs = require('fs');
  const version = fs.readFileSync('platform_support.py', 'utf8').match(/VERSION = '([^']+)'/)[1];
  const tag = 'v' + version;
  const {owner, repo} = context.repo;
  let release;
  try { release = (await github.rest.repos.getReleaseByTag({owner, repo, tag})).data; }
  catch (error) { if (error.status !== 404) throw error; }
  if (!release) {
    try {
      release = (await github.rest.repos.createRelease({owner, repo, tag_name: tag,
        target_commitish: context.sha, name: '知课 ' + version + ' · Windows & macOS', prerelease: true,
        body: 'v0.4.0 更新：每节播完后核对平台完成标记，未完成时自动重播（最多 2 次），仍未完成的小节在结束时列出；进入课程后核对课程名；目录可读取章节名、小节编号和第三级小节，同名小节可分别选择；运行记录自动保存到本机；改用普通 Edge 窗口，登录状态通常可保留；修复 1.0 倍速时误点小节反复跳节，以及章节测试后容易中断的问题；界面精简。旧版保存的“上次播放”可能需要重新选择一次。Windows 10/11 x64 与 macOS 14+ 桌面预览版，各平台包通过原生系统本地视频自检后分别上传，请按实际提供的文件下载。Windows 完整解压 ZIP 后运行 Zhike.exe；Mac 按芯片下载 arm64 或 x64 DMG。需要本机 Edge，首次使用需手动登录。尚未使用真实账号验证课程完成记录；自动答案不保证正确。应用未购买 Windows 代码签名 / Apple Developer ID 签名与公证。'})).data;
    } catch (error) {
      if (error.status !== 422) throw error; // Another architecture may create the same release first.
      release = (await github.rest.repos.getReleaseByTag({owner, repo, tag})).data;
    }
  }
  const existing = (await github.rest.repos.listReleaseAssets({owner, repo, release_id: release.id})).data;
  for (const name of fs.readdirSync('release')) {
    const old = existing.find(a => a.name === name);
    if (old) await github.rest.repos.deleteReleaseAsset({owner, repo, asset_id: old.id});
    await github.rest.repos.uploadReleaseAsset({owner, repo, release_id: release.id, name,
      headers: {'content-type': name.endsWith('.json') ? 'application/json' : 'application/octet-stream'},
      data: fs.readFileSync('release/' + name)});
  }
};
