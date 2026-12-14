"""Native macOS build (Apple Silicon or Intel). Run using the desktop virtual environment."""
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    if sys.platform != 'darwin':
        raise SystemExit('Build the macOS app on a Mac.')
    sys.path.insert(0, str(ROOT))
    from PySide6.QtWidgets import QApplication
    from desktop import app_icon
    app = QApplication.instance() or QApplication([])
    output = ROOT / 'build' / 'mac'
    iconset = output / 'Zhike.iconset'
    iconset.mkdir(parents=True, exist_ok=True)
    for base in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            suffix = '@2x' if scale == 2 else ''
            app_icon(base * scale).pixmap(base * scale, base * scale).save(
                str(iconset / f'icon_{base}x{base}{suffix}.png'))
    subprocess.run(['iconutil', '-c', 'icns', str(iconset), '-o', str(output / 'Zhike.icns')], check=True)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                    '--workpath', 'build/pyinstaller', 'macos.spec'], cwd=ROOT, check=True)
    print('App ready:', ROOT / 'dist' / '知课.app')


if __name__ == '__main__':
    main()
