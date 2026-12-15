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
        body: 'v0.3.2 将新安装及命令行的默认倍速设为 1.0，便于观察平台进度；已有设置仍会记忆，请在应用中确认 1.0 ×。这不表示已确认倍速是进度不足的原因。新增：按真实课程目录搜索并选择起始小节、预览播放顺序、连续或单节播放、按课程记住上次小节并核对目录后续播。仅记录小节，不保存精确秒数或平台完成状态。Windows 10/11 x64 与 macOS 14+ 桌面预览版。各平台包通过原生系统本地视频自检后分别上传，请按实际提供的文件下载。Windows 完整解压 ZIP 后运行 Zhike.exe；Mac 按芯片下载 arm64 或 x64 DMG。需要本机 Edge，仍需手动登录。尚未验证真实课程完成记录；自动答案不保证正确。应用未购买 Windows 代码签名 / Apple Developer ID 签名与公证。'})).data;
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
