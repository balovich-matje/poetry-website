'use strict';

// The reading page remains usable without JavaScript.
const root = document.documentElement;
const modes = ['day', 'night', 'auto'];
const buttons = modes.map(mode => document.querySelector(`#theme-${mode}`));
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

function refreshTheme() {
  root.dataset.theme = manualTheme || automaticTheme();
  buttons.forEach((button, index) => {
    button.setAttribute('aria-pressed', String(modes[index] === (manualTheme || 'auto')));
  });
}

refreshTheme();
const controls = document.querySelector('.theme-controls');
if (controls) controls.hidden = false;
buttons.forEach((button, index) => button.addEventListener('click', () => {
  manualTheme = modes[index] === 'auto' ? null : modes[index];
  try {
    if (manualTheme) localStorage.setItem(key, manualTheme);
    else localStorage.removeItem(key);
  } catch { /* Session-only choice when storage is unavailable. */ }
  refreshTheme();
}));
