"""Package a previously built native app and include human-readable instructions."""
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platform_support import VERSION


def main():
    output = ROOT / 'release'
    output.mkdir(exist_ok=True)
    arch = {'AMD64': 'x64', 'x86_64': 'x64', 'arm64': 'arm64'}.get(platform.machine(), platform.machine())
    if sys.platform == 'win32':
        app = ROOT / 'dist/Zhike'
        shutil.copy2(ROOT / 'DESKTOP_APP.md', app / '使用说明.md')
        archive = Path(shutil.make_archive(str(output / f'Zhike-{VERSION}-Windows-{arch}'), 'zip',
                                           root_dir=ROOT / 'dist', base_dir='Zhike'))
    elif sys.platform == 'darwin':
        stage = ROOT / 'build/dmg-stage'
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        shutil.copytree(ROOT / 'dist/知课.app', stage / '知课.app', symlinks=True)
        (stage / 'Applications').symlink_to('/Applications')
        shutil.copy2(ROOT / 'DESKTOP_APP.md', stage / '使用说明.md')
        archive = output / f'Zhike-{VERSION}-macOS-{arch}.dmg'
        subprocess.run(['hdiutil', 'create', '-volname', '知课 ' + VERSION, '-srcfolder', str(stage),
                        '-ov', '-format', 'UDZO', str(archive)], check=True)
        subprocess.run(['hdiutil', 'verify', str(archive)], check=True)
    else:
        raise SystemExit('Package on Windows or macOS.')
    check = ROOT / 'build/packaged-check/packaged-check.json'
    manifest = {'version': VERSION, 'platform': sys.platform, 'architecture': arch,
                'file': archive.name, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'size_bytes': archive.stat().st_size,
                'self_check': json.loads(check.read_text(encoding='utf-8')) if check.exists() else None}
    (output / (archive.name + '.json')).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(archive)


if __name__ == '__main__':
    main()
