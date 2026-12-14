# Build with: python -m PyInstaller --noconfirm --clean macos.spec
from pathlib import Path

root = Path(SPECPATH)
import platform
import runpy
version = runpy.run_path(str(root / 'platform_support.py'))['VERSION']
a = Analysis(
    [str(root / 'desktop.py')],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / 'answer_bank.json'), '.'), (str(root / 'assets'), 'assets')],
    hiddenimports=['auto_play', 'desktop_check'],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tkinter', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtWebEngineCore'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='Zhike',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, argv_emulation=False, target_arch=platform.machine(),
    codesign_identity=None, entitlements_file=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Zhike')
app = BUNDLE(
    coll, name='知课.app', icon=str(root / 'build/mac/Zhike.icns'),
    bundle_identifier='app.zhike.local',
    info_plist={
        'CFBundleName': '知课',
        'CFBundleDisplayName': '知课',
        'CFBundleShortVersionString': version,
        'CFBundleVersion': version,
        'LSMinimumSystemVersion': '14.0',
        'NSHighResolutionCapable': True,
    },
)
