'use strict';

// Demo-only palette controls; the reading page remains usable without JavaScript.
const root = document.documentElement;
const toggle = document.querySelector('#theme-toggle');
const auto = document.querySelector('#theme-auto');
const key = 'poetry-demo-theme';
let manualTheme = null;

try {
  const saved = localStorage.getItem(key);
  if (saved === 'day' || saved === 'night') manualTheme = saved;
} catch { /* Automatic time-based palette still works without storage. */ }

function automaticTheme() {
  const hour = new Date().getHours();
  return hour >= 7 && hour < 19 ? 'day' : 'night';
}

function applyTheme(theme) {
  root.dataset.theme = theme;
  toggle.textContent = theme === 'day' ? 'Ночь' : 'День';
  toggle.setAttribute('aria-label', theme === 'day' ? 'Включить ночную палитру' : 'Включить дневную палитру');
}

function refreshTheme() {
  applyTheme(manualTheme || automaticTheme());
}

refreshTheme();
toggle.addEventListener('click', () => {
  manualTheme = root.dataset.theme === 'day' ? 'night' : 'day';
  try { localStorage.setItem(key, manualTheme); } catch { /* Session-only choice. */ }
  refreshTheme();
});
auto.addEventListener('click', () => {
  manualTheme = null;
  try { localStorage.removeItem(key); } catch { /* Automatic choice remains active for this page. */ }
  refreshTheme();
});
