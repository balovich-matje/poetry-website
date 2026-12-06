import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import vm from 'node:vm';

const source = await readFile(new URL('../site/demo.js', import.meta.url), 'utf8');

function load({hour, saved = null} = {}) {
  const listeners = {};
  const elements = Object.fromEntries(['theme-toggle', 'theme-auto'].map(id => [id, {
    textContent: '', attributes: {}, addEventListener(type, fn) { listeners[`${id}:${type}`] = fn; },
    setAttribute(name, value) { this.attributes[name] = value; },
  }]));
  const store = new Map(saved ? [['poetry-demo-theme', saved]] : []);
  class LocalDate extends Date { getHours() { return hour; } }
  const context = {
    document: { documentElement: { dataset: {} }, querySelector(selector) { return elements[selector.slice(1)]; } },
    localStorage: { getItem(key) { return store.get(key) ?? null; }, setItem(key, value) { store.set(key, value); }, removeItem(key) { store.delete(key); } },
    Date: LocalDate,
  };
  vm.runInNewContext(source, context);
  return {root: context.document.documentElement, elements, listeners, store};
}

test('automatic palette uses local hours and treats 07:00 through 18:59 as day', () => {
  assert.equal(load({hour: 6}).root.dataset.theme, 'night');
  assert.equal(load({hour: 7}).root.dataset.theme, 'day');
  assert.equal(load({hour: 18}).root.dataset.theme, 'day');
  assert.equal(load({hour: 19}).root.dataset.theme, 'night');
});

test('manual theme persists and automatic control clears it', () => {
  const page = load({hour: 10});
  page.listeners['theme-toggle:click']();
  assert.equal(page.root.dataset.theme, 'night');
  assert.equal(page.store.get('poetry-demo-theme'), 'night');
  assert.equal(page.elements['theme-toggle'].attributes['aria-label'], 'Включить дневную палитру');
  page.listeners['theme-auto:click']();
  assert.equal(page.root.dataset.theme, 'day');
  assert.equal(page.store.has('poetry-demo-theme'), false);
});

test('a remembered manual palette overrides the clock', () => {
  assert.equal(load({hour: 12, saved: 'night'}).root.dataset.theme, 'night');
});
