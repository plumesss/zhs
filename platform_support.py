"""Native Edge discovery shared by the desktop and command-line clients."""
import os
from pathlib import Path
import sys

VERSION = '0.4.0'


def _registered_edge():
    if sys.platform != 'win32':
        return []
    import winreg
    found = []
    key = r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe'
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                    value, _ = winreg.QueryValueEx(handle, None)
                    found.append(Path(os.path.expandvars(value.strip('"'))))
            except OSError:
                pass
    return found


def edge_executable(target_platform=None, environ=None, home=None):
    target_platform = target_platform or sys.platform
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    candidates = []
    if target_platform == 'darwin':
        for root in (Path('/Applications'), home / 'Applications'):
            candidates.append(root / 'Microsoft Edge.app/Contents/MacOS/Microsoft Edge')
    elif target_platform == 'win32':
        candidates.extend(_registered_edge())
        for variable in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA'):
            root = next((value for key, value in environ.items() if key.upper() == variable), None)
            if root:
                candidates.append(Path(root) / 'Microsoft/Edge/Application/msedge.exe')
    else:
        candidates.extend(Path(path) for path in ('/opt/microsoft/msedge/msedge', '/usr/bin/microsoft-edge'))
    return next((str(path) for path in candidates if path.is_file()), None)


def edge_launch_options():
    executable = edge_executable()
    return {'executable_path': executable} if executable else {'channel': 'msedge'}


def data_folder():
    """知课在本机保存数据的目录"""
    if sys.platform == 'darwin':
        root = Path.home() / 'Library/Application Support'
    elif sys.platform == 'win32':
        root = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local')
    else:
        root = Path.home() / '.local/share'
    return root / 'Zhike'


def edge_profile():
    """知课专用的 Edge 配置目录（Edge 不允许对日常配置开启本机连接）"""
    return data_folder() / 'Edge'

