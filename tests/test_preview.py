import subprocess
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entry = ROOT / 'preview.mjs'
        if not entry.is_file():
            return
        cls.server = subprocess.Popen(['node', str(entry), '127.0.0.1', '0'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        cls.addClassCleanup(cls.stop)
        assert cls.server.stdout is not None
        cls.url = cls.server.stdout.readline().strip()

    @classmethod
    def stop(cls):
        cls.server.terminate()
        cls.server.communicate(timeout=5)

    def get(self, path, headers=None, method=None):
        self.assertTrue(hasattr(self, 'url') and self.url.startswith('http://'), 'Preview server has not been built')
        return urlopen(Request(self.url.rstrip('/') + path, headers=headers or {}, method=method), timeout=5)

    def test_rejects_public_ipv4_before_listening(self):
        result = subprocess.run(
            ['node', str(ROOT / 'preview.mjs'), '8.8.8.8', '8046'],
            capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('RFC1918', result.stderr)
        self.assertNotIn('http://8.8.8.8:', result.stdout)

    def test_mobile_audio_byte_range(self):
        with self.get('/assets/bereg.mp3', {'Range': 'bytes=0-1'}) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.headers['Content-Type'], 'audio/mpeg')
            self.assertRegex(response.headers['Content-Range'], r'^bytes 0-1/\d+$')
            self.assertEqual(len(response.read()), 2)
        with self.assertRaises(HTTPError) as error:
            self.get('/assets/bereg.mp3', {'Range': 'bytes=999999999-'})
        self.assertEqual(error.exception.code, 416)
        error.exception.close()

    def test_retired_classic_routes_are_not_served(self):
        for path in ('/classic', '/classic/', '/classic/index.html', '/classic/styles.css', '/classic/demo.js', '/classc/'):
            with self.assertRaises(HTTPError) as error:
                self.get(path)
            self.assertEqual(error.exception.code, 404, path)
            error.exception.close()

    def test_gallery_assets_are_served(self):
        for path, mime in (('/gallery.css', 'text/css'), ('/assets/ink-mark.svg', 'image/svg+xml')):
            with self.get(path) as response:
                self.assertEqual(response.headers.get_content_type(), mime)
                self.assertTrue(response.read())

    def test_serves_demo_not_repository(self):
        with self.get('/', method='HEAD') as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b'')
        for path in ('/.git/config', '/docs/brief.md', '/%2e%2e/README.md'):
            with self.assertRaises(HTTPError) as error:
                self.get(path)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
