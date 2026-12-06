import argparse
import base64
import hashlib
import hmac
import html
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

TTL = 43200
MAX_AUDIO = 3 * 1024 * 1024
ID = re.compile(r'[a-zA-Z0-9_-]{1,80}')
MEDIA = re.compile(r'/media/([a-f0-9]{32})')
STATIC_AUDIO = {'assets/bereg.mp3', 'assets/lastochki.mp3'}
SECTIONS = ('poems', 'translations', 'audio')


def enc(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def digest(password, salt=None):
    salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 240000)
    return salt + '$' + derived.hex()


def strong(value):
    return isinstance(value, str) and 12 <= len(value) <= 256


def password_matches(value, saved):
    if not strong(value) or not re.fullmatch(r'[0-9a-f]{32}\$[0-9a-f]{64}', saved):
        return False
    return hmac.compare_digest(saved, digest(value, saved.split('$')[0]))


def seed(source):
    def decode(text):
        return html.unescape(re.sub(r'<br\s*/?>', '\n', text))
    poems = []
    for ident, title, body in re.findall(r'<details id="poem-([^"]+)"><summary>.*?<span class="entry-title">(.*?)</span>.*?<p class="verse">(.*?)</p>', source, re.S):
        poem = {'id': ident, 'title': decode(title), 'text': decode(body)}
        if ident in ('shore', 'swifts'):
            poem['audioId'] = ident + '-audio'
        poems.append(poem)
    translation = re.search(r'<h3>([^<]+)</h3><p class="verse">(.*?)</p></div>\s*<div><h3>([^<]+)</h3><p class="verse">(.*?)</p>', source, re.S)
    bio = re.search(r'<div class="about-text"><p>(.*?)</p>', source, re.S)
    if not poems or not translation or not bio:
        raise ValueError('Missing seed sections in the site template')
    return {
        'poems': poems,
        'translations': [{'id': 'yard-light', 'title': decode(translation[3]), 'originalTitle': decode(translation[1]), 'original': decode(translation[2]), 'text': decode(translation[4])}],
        'audio': [{'id': 'shore-audio', 'title': 'Берег', 'url': 'assets/bereg.mp3'}, {'id': 'swifts-audio', 'title': 'Ласточки', 'url': 'assets/lastochki.mp3'}],
        'notes': decode(bio[1]),
    }


def clean(c, data):
    if not isinstance(data, dict):
        raise ValueError('Некорректные данные публикации')
    def text(value, limit, required=False):
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError('Заполните обязательные поля и проверьте длину текста')
        return value.replace('\r\n', '\n').replace('\r', '\n')
    out: dict[str, Any] = {'notes': text(data.get('notes'), 20000)}
    for section in SECTIONS:
        items = data.get(section)
        if not isinstance(items, list) or len(items) > 250:
            raise ValueError('Некорректный список публикаций')
        out[section] = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('Некорректная публикация')
            ident = text(item.get('id'), 80, True)
            if not ID.fullmatch(ident) or ident in seen:
                raise ValueError('Некорректный идентификатор публикации')
            seen.add(ident)
            entry = {'id': ident, 'title': text(item.get('title'), 200, True)}
            if section == 'audio':
                url = text(item.get('url'), 100, True)
                match = MEDIA.fullmatch(url)
                if url not in STATIC_AUDIO and (not match or not c.execute('SELECT 1 FROM media WHERE id=?', (match[1],)).fetchone()):
                    raise ValueError('Запись не найдена в медиахранилище')
                entry['url'] = url
            else:
                entry['text'] = text(item.get('text'), 50000, True)
                if section == 'translations':
                    entry['original'] = text(item.get('original', ''), 50000)
                    entry['originalTitle'] = text(item.get('originalTitle', ''), 200)
                elif isinstance(item.get('audioId'), str) and ID.fullmatch(item['audioId']):
                    entry['audioId'] = item['audioId']
            out[section].append(entry)
    if len(enc(out).encode()) > 256000:
        raise ValueError('Архив слишком большой для текущей версии редактора')
    return out


class App:
    def __init__(self, db, site, password_file, insecure, origin):
        self.db = Path(db)
        self.site = Path(site)
        self.template = (self.site / 'index.html').read_text(encoding='utf8')
        self.insecure, self.origin = insecure, origin
        self.lock = threading.RLock()
        self.sessions, self.failures = {}, []
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.executescript('CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL); CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, stack TEXT NOT NULL, data TEXT NOT NULL, action TEXT NOT NULL); CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY, mime TEXT NOT NULL, data BLOB NOT NULL);')
            if not self.get(c, 'data'):
                self.set(c, 'data', enc(seed(self.template)))
            for k, v in [('revision', '0'), ('lastAction', 'null'), ('lastHistory', 'null')]:
                c.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', (k, v))
            if not self.get(c, 'password'):
                initial = Path(password_file).read_text().strip()
                if not strong(initial):
                    raise ValueError('Initial editor password must be 12–256 characters')
                self.set(c, 'password', digest(initial))

    @contextmanager
    def conn(self):
        c = sqlite3.connect(str(self.db), timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    @staticmethod
    def get(c, key):
        row = c.execute('SELECT v FROM meta WHERE k=?', (key,)).fetchone()
        return row['v'] if row else None

    @staticmethod
    def set(c, key, value):
        c.execute('INSERT INTO meta VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (key, value))

    def state(self, c):
        result = {k: json.loads(self.get(c, k) or 'null') for k in ('data', 'revision', 'lastAction', 'lastHistory')}
        for action in ('undo', 'redo'):
            result['can' + action.capitalize()] = bool(c.execute('SELECT 1 FROM snapshots WHERE stack=? LIMIT 1', (action,)).fetchone())
        return result

    def mutate(self, c, mode, d):
        state = self.state(c)
        if type(d.get('revision')) is not int or d['revision'] != state['revision']:
            return 409, {'error': 'Данные уже изменены. Проверьте обновлённый список.'}
        previous = enc(state['data'])
        if mode == 'save':
            action = d.get('action')
            if not isinstance(action, str) or not action.strip() or len(action) > 350:
                raise ValueError('Некорректное описание действия')
            after = enc(clean(c, d.get('data')))
            if after == previous:
                return 200, state
            c.execute("DELETE FROM snapshots WHERE stack='redo'")
            c.execute("INSERT INTO snapshots(stack,data,action) VALUES('undo',?,?)", (previous, action))
            c.execute("DELETE FROM snapshots WHERE stack='undo' AND id NOT IN (SELECT id FROM snapshots WHERE stack='undo' ORDER BY id DESC LIMIT 100)")
            self.set(c, 'lastAction', enc(action))
        else:
            row = c.execute('SELECT id,data,action FROM snapshots WHERE stack=? ORDER BY id DESC LIMIT 1', (mode,)).fetchone()
            if row is None:
                return 409, {'error': 'Нет доступных действий'}
            other = 'redo' if mode == 'undo' else 'undo'
            c.execute('DELETE FROM snapshots WHERE id=?', (row['id'],))
            c.execute('INSERT INTO snapshots(stack,data,action) VALUES(?,?,?)', (other, previous, row['action']))
            after = row['data']
            self.set(c, 'lastAction', 'null')
            self.set(c, 'lastHistory', enc(('Отменено: ' if mode == 'undo' else 'Повторено: ') + row['action']))
        self.set(c, 'data', after)
        self.set(c, 'revision', str(state['revision'] + 1))
        return 200, self.state(c)


def render(template, data):
    esc = html.escape
    def verse(value):
        return '<br>'.join(esc(value).split('\n'))
    def section(source, marker, next_id, entries):
        prefix = '(' + re.escape(marker) + r').*?(</div>\s*</section>\s*<section class="chapter" id="' + next_id + '")'
        page, count = re.subn(prefix, lambda m: m[1] + '\n' + '\n'.join(entries) + '\n' + m[2], source, count=1, flags=re.S)
        if count != 1:
            raise ValueError(f'Cannot render section before {next_id}: check the template')
        return page
    audio_ids = {a['id'] for a in data['audio']}
    poems = []
    for i, p in enumerate(data['poems'], 1):
        aid = p.get('audioId')
        link = f'<a class="text-link" href="#voice-{esc(aid)}">Слушать запись ↘</a>' if aid in audio_ids else ''
        poems.append(f'<details id="poem-{esc(p["id"])}"><summary><span class="label" aria-hidden="true">{i:02}</span><span class="entry-title">{esc(p["title"])}</span></summary><div class="reading"><p class="verse">{verse(p["text"])}</p>{link}</div></details>')
    source = section(template, '<div class="entries poem-list">', 'translations', poems or ['<p>Пока нет стихотворений.</p>'])
    count = len(poems)
    ending = 'стихотворений' if 11 <= count % 100 <= 14 else ({1: 'стихотворение', 2: 'стихотворения', 3: 'стихотворения', 4: 'стихотворения'}.get(count % 10, 'стихотворений'))
    source = source.replace('«Линия берега» · 10 стихотворений', f'«Линия берега» · {count} {ending}')
    translations = []
    for t in data['translations']:
        original = (f'<div lang="es"><h3>{esc(t.get("originalTitle") or "Original")}</h3><p class="verse">{verse(t["original"])}</p></div>' if t['original'] else '')
        translations.append(f'<details open><summary><span class="label">Испанский → русский</span><span class="entry-title">{esc(t["title"])}</span></summary><div class="reading"><div class="bilingual">{original}<div><h3>{esc(t["title"])}</h3><p class="verse">{verse(t["text"])}</p></div></div></div></details>')
    source = section(source, '<div class="entries">', 'audio', translations or ['<p>Пока нет переводов.</p>'])
    audio = [f'<article id="voice-{esc(a["id"])}"><div><span class="label">Запись {i:02}</span><h3 id="track-{i}">{esc(a["title"])}</h3></div><audio controls preload="none" src="{esc(a["url"])}" aria-labelledby="track-{i}"></audio></article>' for i, a in enumerate(data['audio'], 1)]
    source = section(source, '<div class="entries tracks">', 'about', audio or ['<p>Пока нет аудиозаписей.</p>'])
    if any(a['url'] not in STATIC_AUDIO for a in data['audio']):
        source = source.replace('Демоозвучка — синтетический голос, не запись автора.', 'Записи чтений и демонстрационные аудиофайлы.')
    return re.sub(r'(<div class="about-text"><p>).*?(</p></div>)', lambda m: m[1] + verse(data['notes']) + m[2], source, count=1, flags=re.S)


def media_type(name, raw):
    suffix = Path(name).suffix.lower()
    if suffix == '.mp3' and (raw.startswith(b'ID3') or (len(raw) >= 2 and raw[0] == 255 and raw[1] & 224 == 224)):
        return 'audio/mpeg'
    if suffix == '.m4a' and raw[4:8] == b'ftyp':
        return 'audio/mp4'
    if suffix == '.wav' and raw[:4] == b'RIFF' and raw[8:12] == b'WAVE':
        return 'audio/wav'
    raise ValueError('Недопустимый аудиофайл')


def serve(app, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def send(self, code, payload, mime='application/json; charset=utf-8', headers=None):
            body = payload if isinstance(payload, bytes) else (enc(payload) if isinstance(payload, dict) else payload).encode()
            self.send_response(code)
            for k, v in {'Content-Type': mime, 'Content-Length': str(len(body)), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', **(headers or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def token(self):
            try:
                jar = SimpleCookie(self.headers.get('Cookie', ''))
                entry = jar.get('cms_session')
                return entry.value if entry else ''
            except CookieError:
                return ''

        def cookie(self, token, age):
            return f'cms_session={token}; HttpOnly; SameSite=Strict; Path=/api/editor/; Max-Age={age}' + ('' if app.insecure else '; Secure')

        def authorized(self):
            with app.lock:
                return app.sessions.get(self.token(), 0) > time.monotonic()

        def body(self):
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Ожидается JSON')
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= MAX_AUDIO * 4 // 3 + 8192:
                raise ValueError('Некорректный размер запроса')
            try:
                data = json.loads(self.rfile.read(size))
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                raise ValueError('Некорректный JSON') from error
            if not isinstance(data, dict):
                raise ValueError('Некорректный запрос')
            return data

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/':
                with app.conn() as c:
                    data = json.loads(app.get(c, 'data') or '{}')
                return self.send(200, render(app.template, data), 'text/html; charset=utf-8')
            if path == '/api/editor/state':
                if not self.authorized():
                    return self.send(401, {'error': 'Требуется вход'})
                with app.conn() as c:
                    c.execute('BEGIN')
                    data = app.state(c)
                return self.send(200, data)
            match = MEDIA.fullmatch(path)
            if match:
                with app.conn() as c:
                    row = c.execute('SELECT mime,data FROM media WHERE id=?', (match[1],)).fetchone()
                if row:
                    body = row['data']
                    head = {'Accept-Ranges': 'bytes'}
                    value = self.headers.get('Range')
                    if not value:
                        return self.send(200, body, row['mime'], head)
                    r = re.fullmatch(r'bytes=(\d{0,16})-(\d{0,16})', value)
                    if r and (r[1] or r[2]):
                        start = int(r[1]) if r[1] else max(0, len(body) - int(r[2]))
                        end = min(int(r[2]), len(body) - 1) if r[1] and r[2] else len(body) - 1
                        if start <= end:
                            head['Content-Range'] = f'bytes {start}-{end}/{len(body)}'
                            return self.send(206, body[start:end+1], row['mime'], head)
                    return self.send(416, b'', row['mime'], {'Content-Range': f'bytes */{len(body)}', **head})
            return self.send(404, {'error': 'Не найдено'})

        do_HEAD = do_GET

        def do_POST(self):
            path = urlsplit(self.path).path
            if (app.origin and self.headers.get('Origin') != app.origin) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
                return self.send(403, {'error': 'Недопустимый источник'})
            try:
                d = self.body()
                if path == '/api/editor/login':
                    now = time.monotonic()
                    with app.lock, app.conn() as c:
                        app.failures = [t for t in app.failures if now - t < 60]
                        if len(app.failures) >= 10:
                            return self.send(429, {'error': 'Слишком много попыток. Попробуйте через минуту.'})
                        pw = d.get('password')
                        saved = app.get(c, 'password') or ''
                        if d.get('user') != 'admin' or not password_matches(pw, saved):
                            app.failures.append(now)
                            return self.send(401, {'error': 'Неверный логин или пароль'})
                        token = secrets.token_urlsafe(32)
                        app.sessions = {key: expiry for key, expiry in app.sessions.items() if expiry > now}
                        if len(app.sessions) >= 64:
                            app.sessions.pop(next(iter(app.sessions)))
                        app.sessions[token] = now + TTL
                    return self.send(200, {'ok': True}, headers={'Set-Cookie': self.cookie(token, TTL)})
                if not self.authorized():
                    return self.send(401, {'error': 'Требуется вход'})
                if path == '/api/editor/logout':
                    with app.lock:
                        app.sessions.pop(self.token(), None)
                    return self.send(200, {'ok': True}, headers={'Set-Cookie': self.cookie('', 0)})
                mode = path.removeprefix('/api/editor/')
                if mode in ('save', 'undo', 'redo'):
                    with app.lock, app.conn() as c:
                        if not self.authorized():
                            return self.send(401, {'error': 'Требуется вход'})
                        c.execute('BEGIN IMMEDIATE')
                        code, result = app.mutate(c, mode, d)
                    return self.send(code, result)
                if mode == 'upload':
                    name, encoded = d.get('name'), d.get('data')
                    if not isinstance(name, str) or not isinstance(encoded, str):
                        raise ValueError('Недопустимый аудиофайл')
                    raw = base64.b64decode(encoded, validate=True)
                    if not 0 < len(raw) <= MAX_AUDIO:
                        raise ValueError('Аудиофайл должен быть не больше 3 МБ')
                    mime, ident = media_type(name, raw), secrets.token_hex(16)
                    with app.lock, app.conn() as c:
                        if not self.authorized():
                            return self.send(401, {'error': 'Требуется вход'})
                        if c.execute('SELECT COALESCE(SUM(length(data)), 0) FROM media').fetchone()[0] + len(raw) > 100 * 1024 * 1024:
                            raise ValueError('Медиахранилище заполнено')
                        c.execute('INSERT INTO media VALUES(?,?,?)', (ident, mime, raw))
                    return self.send(200, {'url': '/media/' + ident})
                if mode == 'password':
                    old, new = d.get('current'), d.get('password')
                    if not strong(old) or not strong(new):
                        raise ValueError('Пароль должен содержать от 12 до 256 символов')
                    with app.lock, app.conn() as c:
                        if not self.authorized():
                            return self.send(401, {'error': 'Требуется вход'})
                        saved = app.get(c, 'password') or ''
                        if not password_matches(old, saved):
                            raise ValueError('Неверный текущий пароль')
                        app.set(c, 'password', digest(new))
                        current = self.token()
                        app.sessions = {current: app.sessions[current]}
                    return self.send(200, {'ok': True})
                return self.send(404, {'error': 'Не найдено'})
            except (ValueError, KeyError) as error:
                return self.send(400, {'error': str(error) or 'Некорректный запрос'})
            except sqlite3.Error:
                return self.send(503, {'error': 'Хранилище временно недоступно'})

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'http://127.0.0.1:{server.server_port}', flush=True)
    server.serve_forever()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8746)
    for name in ('db', 'site', 'password-file'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--insecure-cookie', action='store_true')
    parser.add_argument('--origin')
    args = parser.parse_args()
    if not args.insecure_cookie and not args.origin:
        parser.error('--origin is required with secure cookies')
    serve(App(args.db, args.site, args.password_file, args.insecure_cookie, args.origin), args.port)


if __name__ == '__main__':
    main()
