import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from platform_support import edge_executable, edge_launch_options


class EdgeDiscoveryTests(unittest.TestCase):
    def test_mac_user_install(self):
        with tempfile.TemporaryDirectory() as home:
            binary = Path(home) / 'Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'
            binary.parent.mkdir(parents=True)
            binary.touch()
            with patch('platform_support.Path.is_file', autospec=True,
                       side_effect=lambda path: path == binary):
                self.assertEqual(edge_executable('darwin', home=home), str(binary))

    def test_windows_machine_and_user_installs(self):
        with tempfile.TemporaryDirectory() as root:
            binary = Path(root) / 'Microsoft/Edge/Application/msedge.exe'
            binary.parent.mkdir(parents=True)
            binary.touch()
            with patch('platform_support._registered_edge', return_value=[]):
                for variable in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
                    with self.subTest(variable=variable):
                        self.assertEqual(edge_executable('win32', {variable: root}), str(binary))
                self.assertIsNone(edge_executable('win32', {}))

    def test_registered_custom_windows_install(self):
        with tempfile.TemporaryDirectory() as root:
            binary = Path(root) / 'msedge.exe'
            binary.touch()
            with patch('platform_support._registered_edge', return_value=[binary]):
                self.assertEqual(edge_executable('win32', {}), str(binary))

    def test_launch_uses_detected_binary_with_channel_fallback(self):
        with patch('platform_support.edge_executable', return_value='custom edge'):
            self.assertEqual(edge_launch_options(), {'executable_path': 'custom edge'})
        with patch('platform_support.edge_executable', return_value=None):
            self.assertEqual(edge_launch_options(), {'channel': 'msedge'})
