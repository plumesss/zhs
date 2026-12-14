"""Build a Windows portable folder using native Python on Windows."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    if sys.platform != 'win32':
        raise SystemExit('Build the Windows app on Windows; cross-compiling is not supported.')
    sys.path.insert(0, str(ROOT))
    from PySide6.QtWidgets import QApplication
    from desktop import app_icon
    app = QApplication.instance() or QApplication([])
    output = ROOT / 'build/windows'
    output.mkdir(parents=True, exist_ok=True)
    if not app_icon(256).pixmap(256, 256).save(str(output / 'Zhike.ico'), 'ICO'):
        raise SystemExit('Could not create Windows icon.')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                    '--workpath', 'build/pyinstaller', 'windows.spec'], cwd=ROOT, check=True)
    print('App ready:', ROOT / 'dist/Zhike/Zhike.exe')


if __name__ == '__main__':
    main()
