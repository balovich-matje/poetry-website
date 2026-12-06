import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { parsePoems, moveItem, saveEntry, deleteEntry, validateAudio } from '../admin/editor.js';

test('TXT import preserves blank-line stanza boundaries', () => {
  assert.deepEqual(parsePoems('Берег\nстрока 2\n\n\nновая строфа'), ['Берег\nстрока 2', 'новая строфа']);
});
test('entries can be created, updated, deleted and reordered', () => {
  const list = [];
  const created = saveEntry(list, {title:'Берег', text:'Волна'}, 'poem');
  assert.equal(created.length, 1);
  const edited = saveEntry(created, {...created[0], title:'Новый берег'}, 'poem');
  assert.equal(edited[0].title, 'Новый берег');
  assert.deepEqual(moveItem([{id:'a'},{id:'b'}], 0, 1).map(x=>x.id), ['b','a']);
  assert.deepEqual(deleteEntry(edited, edited[0].id), []);
});
test('audio accepts supported formats and rejects others', () => {
  for (const [name,type] of [['voice.mp3','audio/mpeg'],['voice.m4a','audio/mp4'],['voice.wav','audio/wav']]) assert.equal(validateAudio({name,type,size:10}), true);
  assert.equal(validateAudio({name:'bad.exe',type:'application/octet-stream',size:10}), false);
  assert.equal(validateAudio({name:'large.mp3',type:'audio/mpeg',size:3*1024*1024+1}), false);
});
test('editor uses the persistent API, history controls, and live-site backlink', async () => {
  const js = await readFile(new URL('../admin/editor.js', import.meta.url), 'utf8');
  const html = await readFile(new URL('../admin/editor.html', import.meta.url), 'utf8');
  assert.match(js, /\/api\/editor\/state/);
  assert.match(js, /\/api\/editor\/save/);
  assert.match(js, /\/api\/editor\/undo/);
  assert.match(js, /\/api\/editor\/redo/);
  assert.match(js, /\/api\/editor\/upload/);
  assert.match(js, /credentials:\s*['"]same-origin['"]/);
  assert.doesNotMatch(js, /localStorage|sessionStorage|DEMO_DATA/);
  assert.match(js, /lastAction/);
  assert.match(js, /lastHistory/);
  assert.match(html, /href="\/"/);
  assert.match(html, /видны на сайте|публикац/i);
});
