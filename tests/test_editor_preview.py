import subprocess
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


class EditorPreviewTests(unittest.TestCase):
    def start(self, *args):
        process = subprocess.Popen(['node', 'preview.mjs', *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, process)
        assert process.stdout is not None
        address = process.stdout.readline().strip()
        self.assertTrue(address.startswith('http://127.0.0.1:'))
        return address.rstrip('/')

    @staticmethod
    def stop(process):
        process.terminate()
        process.communicate(timeout=5)

    def test_editor_mode_is_loopback_only(self):
        result = subprocess.run(['node', 'preview.mjs', '192.168.1.5', '0', '--editor'], cwd=ROOT, capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Editor demo requires 127.0.0.1', result.stderr)

    def test_plain_preview_never_serves_editor(self):
        address = self.start('127.0.0.1', '0')
        for path in ('/editor/', '/editor/editor.js', '/demo-site'):
            with self.assertRaises(HTTPError) as error:
                urlopen(address + path, timeout=3)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()

    def test_editor_preview_serves_editor_assets_and_seed(self):
        address = self.start('127.0.0.1', '0', '--editor')
        for path, mime in (('/editor/', 'text/html'), ('/editor/editor.js', 'text/javascript'), ('/editor/editor.css', 'text/css'), ('/demo-site', 'text/html'), ('/demo-site/assets/bereg.mp3', 'audio/mpeg')):
            with urlopen(address + path, timeout=3) as response:
                self.assertEqual(response.headers.get_content_type(), mime)
                self.assertTrue(response.read())
