'use strict';

// Demo-only. The page and all recordings still work without this script.
const picker = document.querySelector('#theme');
// Start the new demo round at its new default, then remember subsequent choices.
const key = 'poetry-demo-theme-v2';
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
