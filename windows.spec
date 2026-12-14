from pathlib import Path
root = Path(SPECPATH)
a = Analysis(
    [str(root / 'desktop.py')], pathex=[str(root)], binaries=[],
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
    console=False, icon=str(root / 'build/windows/Zhike.ico'),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Zhike')
