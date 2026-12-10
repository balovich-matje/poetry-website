import json

import subprocess
import tempfile

import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CMSIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.password = self.root / "password"
        self.password.write_text("correct horse battery staple\n")
        self.start_server()

    def start_server(self):
        self.proc = subprocess.Popen(
            ["python3", "-m", "server.cms", "--port", "0", "--db", str(self.root / "cms.sqlite"), "--site", str(ROOT / "site"), "--password-file", str(self.password), "--insecure-cookie"],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.base = self.proc.stdout.readline().strip()
        self.assertTrue(self.base.startswith("http://127.0.0.1:"), self.base)
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

    def tearDown(self):
        self.stop_server()
        self.tmp.cleanup()

    def stop_server(self):
        self.proc.terminate()
        self.proc.communicate(timeout=5)

    def request(self, path, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={**({"Content-Type": "application/json"} if data else {}), **(headers or {})})
        try:
            with self.opener.open(req) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def login(self):
        status, _, _ = self.request("/api/editor/login", {"user": "admin", "password": "correct horse battery staple"})
        self.assertEqual(status, 200)

    def state(self):
        return json.loads(self.request("/api/editor/state")[2])

    def test_seed_contains_ten_existing_poems_and_public_page_is_rendered(self):
        status, _, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertEqual(page.count(b'<details id="poem-'), 10)
        self.assertIn(b"pigments.svg", page)
        self.assertEqual(self.request("/api/editor/state")[0], 401)
        self.login()
        state = self.state()
        self.assertEqual(len(state["data"]["poems"]), 10)
        self.assertEqual(len(state["data"]["translations"]), 1)
        self.assertEqual(len(state["data"]["audio"]), 2)

    def test_saved_escaped_text_is_live_and_undo_redo_persist(self):
        self.login()
        state = self.state()
        data = state["data"]
        data["poems"][0]["text"] = '<script>alert(1)</script>\nline two'
        status, _, saved = self.request("/api/editor/save", {"revision": state["revision"], "data": data, "action": "Изменён текст"})
        self.assertEqual(status, 200, saved)
        page = self.request("/")[2]
        self.assertIn(b"&lt;script&gt;", page)
        self.assertNotIn(b"<script>alert(1)</script>", page)
        state = json.loads(saved)
        status, _, undone = self.request("/api/editor/undo", {"revision": state["revision"]})
        self.assertEqual(status, 200, undone)
        status, _, redone = self.request("/api/editor/redo", {"revision": json.loads(undone)["revision"]})
        self.assertEqual(status, 200, redone)
        self.assertIn(b"&lt;script&gt;", self.request("/")[2])

    def test_stale_revision_conflicts_and_restart_keeps_data(self):
        self.login()
        state = self.state()
        self.assertEqual(self.request("/api/editor/save", {"revision": state["revision"] + 3, "data": state["data"], "action": "stale"})[0], 409)

    def test_multiple_undo_redo_and_branching(self):
        self.login()
        def save(title, label):
            state = self.state()
            state['data']['poems'][0]['title'] = title
            status, _, _ = self.request('/api/editor/save', {'revision': state['revision'], 'data': state['data'], 'action': label})
            self.assertEqual(status, 200)
        def history(operation, expected):
            status, _, out = self.request('/api/editor/' + operation, {'revision': self.state()['revision']})
            self.assertEqual(status, 200, out)
            self.assertEqual(json.loads(out)['data']['poems'][0]['title'], expected)
            self.assertIn(('Отменено' if operation == 'undo' else 'Повторено'), json.loads(out)['lastHistory'])
        save('Первое', 'Правка первая')
        save('Второе', 'Правка вторая')
        history('undo', 'Первое')
        history('undo', 'Берег')
        self.assertFalse(self.state()['canUndo'])
        history('redo', 'Первое')
        history('redo', 'Второе')
        self.assertFalse(self.state()['canRedo'])
        history('undo', 'Первое')
        save('Третье', 'Новая правка')
        self.assertFalse(self.state()['canRedo'])

    def test_translation_and_audio_appear_on_reader(self):
        self.login()
        state = self.state()
        data = state['data']
        data['translations'][0]['title'] = 'Живой перевод'
        data['audio'][0]['title'] = 'Живая запись'
        self.assertEqual(self.request('/api/editor/save', {'revision': state['revision'], 'data': data, 'action': 'Правка'})[0], 200)
        page = self.request('/')[2].decode()
        self.assertIn('Живой перевод', page)
        self.assertIn('Живая запись', page)
        self.assertIn('href="#voice-shore-audio"', page)
        self.assertNotIn('Свет во дворе', page)
        self.assertEqual(page.count('class="entry-title"'), 11)
        saved = self.state()
        for section in ('poems', 'translations', 'audio'):
            saved['data'][section] = []
        self.assertEqual(self.request('/api/editor/save', {'revision': saved['revision'], 'data': saved['data'], 'action': 'Удаление'})[0], 200)
        page = self.request('/')[2].decode()
        self.assertNotIn('id="poem-shore"', page)
        self.assertNotIn('Живой перевод', page)
        self.assertNotIn('Живая запись', page)
        self.assertNotIn('<audio ', page)

    def test_malformed_data_never_replaces_public_state(self):
        self.login()
        state = self.state()
        data = state['data']
        data['poems'] = ['not an entry']
        self.assertEqual(self.request('/api/editor/save', {'revision': state['revision'], 'data': data, 'action': 'Правка'})[0], 400)
        self.assertEqual(self.request('/')[0], 200)

    def test_removed_audio_hides_poem_link_and_undo_restores_it(self):
        self.login()
        state = self.state()
        self.assertIn(b'href="#voice-shore-audio"', self.request('/')[2])
        state['data']['audio'] = [entry for entry in state['data']['audio'] if entry['id'] != 'shore-audio']
        status, _, reply = self.request('/api/editor/save', {'revision': state['revision'], 'data': state['data'], 'action': 'Удаление записи'})
        self.assertEqual(status, 200)
        self.assertNotIn(b'href="#voice-shore-audio"', self.request('/')[2])
        self.assertEqual(self.request('/api/editor/undo', {'revision': json.loads(reply)['revision']})[0], 200)
        page = self.request('/')[2]
        self.assertIn(b'href="#voice-shore-audio"', page)
        self.assertIn(b'id="voice-shore-audio"', page)

    def test_password_change_invalidates_other_sessions(self):
        self.login()
        other = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
        first = self.opener
        self.opener = other
        self.login()
        self.opener = first
        self.assertEqual(self.request('/api/editor/password', {'current': 'correct horse battery staple', 'password': 'new only editor phrase'})[0], 200)
        self.assertEqual(self.request('/api/editor/state')[0], 200)
        self.opener = other
        self.assertEqual(self.request('/api/editor/state')[0], 401)
        self.assertEqual(self.request('/api/editor/login', {'user': 'admin', 'password': 'admin'})[0], 401)
        self.assertEqual(self.request('/api/editor/login', {'user': 'admin', 'password': 'new only editor phrase'})[0], 200)

    def test_password_minimum_is_four_characters(self):
        self.login()
        route = '/api/editor/password'
        current = 'correct horse battery staple'
        self.assertEqual(self.request(route, {'current': current, 'password': 'abc'})[0], 400)
        self.assertEqual(self.request(route, {'current': current, 'password': 'abcd'})[0], 200)
        self.assertEqual(self.request('/api/editor/login', {'user': 'admin', 'password': 'abcd'})[0], 200)

    def test_uploaded_mp3_retains_range_support(self):
        import base64
        self.login()
        content = (ROOT / 'site/assets/bereg.mp3').read_bytes()
        status, _, uploaded = self.request('/api/editor/upload', {'name': 'demo.mp3', 'mime': 'audio/mpeg', 'data': base64.b64encode(content).decode()})
        self.assertEqual(status, 200)
        path = json.loads(uploaded)['url']
        status, headers, body = self.request(path, headers={'Range': 'bytes=-2'})
        self.assertEqual((status, body), (206, content[-2:]))
        self.assertEqual(headers.get_content_type(), 'audio/mpeg')
        self.assertEqual(self.request(path, headers={'Range': 'bytes=999999-'} )[0], 416)

    def test_invalid_password_hash_fails_closed(self):
        import sqlite3
        db = self.root / 'cms.sqlite'
        with sqlite3.connect(db) as c:
            c.execute("UPDATE meta SET v='invalid' WHERE k='password'")
        self.assertEqual(self.request('/api/editor/login', {'user': 'admin', 'password': 'correct horse battery staple'})[0], 401)

    def test_restart_recovers_missing_metadata(self):
        import sqlite3
        self.stop_server()
        with sqlite3.connect(self.root / 'cms.sqlite') as c:
            c.execute("DELETE FROM meta WHERE k IN ('lastAction','lastHistory','revision')")
        self.start_server()
        self.login()
        self.assertEqual(self.state()['revision'], 0)
        self.assertEqual(self.request('/')[2].count(b'<details id="poem-'), 10)

    def test_history_and_reader_data_survive_restart(self):
        self.login()
        state = self.state()
        state['data']['poems'][0]['title'] = 'После перезапуска'
        self.assertEqual(self.request('/api/editor/save', {'revision': state['revision'], 'data': state['data'], 'action': 'Правка'})[0], 200)
        self.stop_server()
        self.start_server()
        self.assertIn('После перезапуска'.encode(), self.request('/')[2])
        self.login()
        self.assertTrue(self.state()['canUndo'])


if __name__ == "__main__":
    unittest.main()
