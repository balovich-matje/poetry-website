import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { isIPv4 } from 'node:net';

const [host = '127.0.0.1', port = '8046', mode] = process.argv.slice(2);
const editor = mode === '--editor';
if (mode !== undefined && !editor) throw new Error('Unrecognized preview mode.');
if (editor && host !== '127.0.0.1') throw new Error('Editor demo requires 127.0.0.1.');
const octets = host.split('.').map(Number);
const isPrivate = isIPv4(host) && (octets[0] === 10 || (octets[0] === 172 && octets[1] >= 16 && octets[1] <= 31) || (octets[0] === 192 && octets[1] === 168));
if ((!isPrivate && host !== '127.0.0.1') || !/^\d+$/.test(port) || Number(port) > 65535) {
  throw new Error('Specify localhost or an RFC1918 IPv4 interface and a port, e.g. 127.0.0.1 8046.');
}

// No directory listings, dynamic path resolution, repo files or upload endpoints.
const names = [
  ['/index.html', 'text/html; charset=utf-8'],
  ['/styles.css', 'text/css; charset=utf-8'],
  ['/gallery.css', 'text/css; charset=utf-8'],
  ['/demo.js', 'text/javascript; charset=utf-8'],
  ['/assets/ink-mark.svg', 'image/svg+xml'],
  ['/assets/Oswald.ttf', 'font/ttf'],
  ['/assets/Oswald-OFL.txt', 'text/plain; charset=utf-8'],
  ['/assets/shore.svg', 'image/svg+xml'],
  ['/assets/pigments.svg', 'image/svg+xml'],
  ['/assets/bereg.mp3', 'audio/mpeg'],
  ['/assets/lastochki.mp3', 'audio/mpeg'],
];
const assets = new Map(await Promise.all(names.map(async ([path, mime]) =>
  [path, {mime, data: await readFile(new URL(`./site${path}`, import.meta.url))}]
)));
assets.set('/', assets.get('/index.html'));
if (editor) {
  for (const [file, mime] of [
    ['editor.html', 'text/html; charset=utf-8'],
    ['editor.css', 'text/css; charset=utf-8'],
    ['editor.js', 'text/javascript; charset=utf-8'],
  ]) {
    const data = await readFile(new URL(`./admin/${file}`, import.meta.url));
    assets.set(file === 'editor.html' ? '/editor/' : `/editor/${file}`, {mime, data});
  }
  assets.set('/demo-site', assets.get('/index.html'));
  for (const path of ['/assets/bereg.mp3', '/assets/lastochki.mp3']) {
    assets.set(`/demo-site${path}`, assets.get(path));
  }
}

function byteRange(header, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec(header);
  if (!match || (!match[1] && !match[2])) return null;
  const start = match[1] ? Number(match[1]) : Math.max(0, size - Number(match[2]));
  const end = match[1] && match[2] ? Math.min(Number(match[2]), size - 1) : size - 1;
  return start <= end && start < size ? [start, end] : null;
}

const server = createServer((req, res) => {
  if (editor && req.headers.host !== `127.0.0.1:${server.address().port}`) {
    res.writeHead(421).end();
    return;
  }
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Robots-Tag', 'noindex, nofollow');
  if (!['GET', 'HEAD'].includes(req.method)) {
    res.writeHead(405, {Allow: 'GET, HEAD'}).end();
    return;
  }
  const asset = assets.get(req.url?.split('?')[0]);
  if (!asset) { res.writeHead(404).end(); return; }
  const {mime, data} = asset;
  res.setHeader('Content-Type', mime);
  let body = data;
  if (mime === 'audio/mpeg') {
    res.setHeader('Accept-Ranges', 'bytes');
    if (req.headers.range) {
      const range = byteRange(req.headers.range, data.length);
      if (!range) {
        res.writeHead(416, {'Content-Range': `bytes */${data.length}`}).end();
        return;
      }
      const [start, end] = range;
      res.statusCode = 206;
      res.setHeader('Content-Range', `bytes ${start}-${end}/${data.length}`);
      body = data.subarray(start, end + 1);
    }
  }
  res.setHeader('Content-Length', body.length);
  res.end(req.method === 'HEAD' ? undefined : body);
});
server.listen(Number(port), host, () => console.log(`http://${host}:${server.address().port}/`));
