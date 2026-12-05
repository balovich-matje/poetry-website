'use strict';

// Demo-only. The page and all recordings still work without this script.
const picker = document.querySelector('#theme');
const key = 'poetry-demo-theme';
const choices = new Set([...picker.options].map(option => option.value));
try {
  const saved = localStorage.getItem(key);
  if (choices.has(saved)) picker.value = saved;
} catch { /* The design picker still works without storage. */ }

function applyTheme() {
  if (choices.has(picker.value)) document.documentElement.dataset.theme = picker.value;
}

applyTheme();
document.querySelector('#demo-options').hidden = false;
picker.addEventListener('change', () => {
  applyTheme();
  try { localStorage.setItem(key, picker.value); } catch { /* Session-only choice. */ }
});
