import test from 'node:test';
import assert from 'node:assert/strict';
import { parsePoems, moveItem, saveEntry, deleteEntry, validateAudio, DEMO_DATA } from '../admin/editor.js';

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
test('demo seed contains editable poem, translation, audio and notes collections', () => {
  assert.ok(DEMO_DATA.poems.length);
  assert.ok(DEMO_DATA.translations.length);
  assert.ok(DEMO_DATA.audio.length);
  assert.equal(typeof DEMO_DATA.notes, 'string');
});
