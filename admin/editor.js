export const DEMO_DATA = {
  poems: [
    {id:'shore',title:'Берег',text:'К утру волна вернула на песок\nобломок синей крашеной доски.\nНе разобрать, с какой она была двери,\nно соль ещё лежала на засове.',kind:'poem'},
    {id:'swifts',title:'Ласточки',text:'Из-под карниза вылетели две.\nНа третью мы напрасно оглянулись.\nТак долго после ливня с крыши лило,\nчто двор успел привыкнуть к тишине.',kind:'poem'}
  ],
  translations:[{id:'yard-light',title:'Свет во дворе',original:'En el patio queda un poco de luz.\nLa tarde se demora en los ladrillos.\nCierro la puerta sin hacer ruido.',text:'Во дворе ещё осталось немного света.\nВечер задержался на кирпичах.\nЯ тихо закрываю дверь.',kind:'translation'}],
  audio:[{id:'shore-audio',title:'Берег',url:'/demo-site/assets/bereg.mp3'},{id:'swifts-audio',title:'Ласточки',url:'/demo-site/assets/lastochki.mp3'}],
  notes:'Илья Ветров — поэт и переводчик с испанского.'
};
const clone = x => JSON.parse(JSON.stringify(x));
export function parsePoems(text) { return String(text).trim().split(/\r?\n\s*\r?\n+/).map(x=>x.trim()).filter(Boolean); }
export function moveItem(items, from, to) { const result=[...items]; if(from<0||from>=result.length||to<0||to>=result.length)return result; result.splice(to,0,result.splice(from,1)[0]); return result; }
export function saveEntry(items, entry, kind='poem') { const value={...entry,id:entry.id||`${kind}-${Date.now()}-${Math.random().toString(36).slice(2,7)}`,kind}; const i=items.findIndex(x=>x.id===value.id); const next=[...items]; if(i<0)next.push(value);else next[i]=value; return next; }
export function deleteEntry(items,id) { return items.filter(x=>x.id!==id); }
export function validateAudio(file) { return !!file && file.size<=3*1024*1024 && /\.(mp3|m4a|wav)$/i.test(file.name) && /^(audio\/(mpeg|mp4|wav|x-wav)|application\/octet-stream)$/.test(file.type||'application/octet-stream'); }
const KEY='poetry-demo-editor-v1';
function readData(){try{return JSON.parse(localStorage.getItem(KEY))||clone(DEMO_DATA)}catch{return clone(DEMO_DATA)}}
function persist(data){localStorage.setItem(KEY,JSON.stringify(data));}
function escapeHTML(s=''){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
if(typeof document!=='undefined'){
 const $=s=>document.querySelector(s); const app=$('#app'); let data=readData();
 const commit=(next,tab)=>{
  try { persist(next); } catch { $('#notice').textContent='Не удалось сохранить: хранилище браузера недоступно или заполнено. Попробуйте уменьшить размер аудио.'; return; }
  data=next; show(tab); $('#notice').textContent='Сохранено в этом браузере.';
 };
 function render(){
  app.innerHTML=`<header><div><p class="eyebrow">ЛИТЕРАТУРНЫЙ АРХИВ · ЛОКАЛЬНЫЙ РЕДАКТОР</p><h1>Публикации</h1></div><button id="logout" class="quiet">Выйти</button></header>
  <nav class="tabs" aria-label="Разделы редактора"><button data-tab="poems">Стихи</button><button data-tab="translations">Переводы</button><button data-tab="audio">Аудио</button><button data-tab="notes">Об авторе</button></nav><p>Изменения видны только в этом браузере и не публикуются на сайте.</p><p id="notice" role="status"></p><section id="panel"></section>`;
  $('#logout').onclick=()=>{sessionStorage.removeItem('editor-auth'); location.reload();};
  document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{$('#notice').textContent='';show(b.dataset.tab);}); show('poems');
 }
 function show(tab){const panel=$('#panel'); document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===tab))); if(tab==='notes'){panel.innerHTML=`<h2>Об авторе</h2><label>Биография<textarea id="notes" rows="8">${escapeHTML(data.notes)}</textarea></label><button id="saveNotes">Сохранить</button>`;$('#saveNotes').onclick=()=>commit({...data,notes:$('#notes').value},tab);return;}
  const arr=data[tab]; panel.innerHTML=`<div class="section-head"><h2>${tab==='poems'?'Стихи':tab==='translations'?'Переводы':'Аудиозаписи'}</h2><button id="add">＋ Добавить</button></div><div class="list">${arr.map((x,i)=>`<article class="item"><div><span class="number">${String(i+1).padStart(2,'0')}</span><strong>${escapeHTML(x.title)}</strong></div><div class="actions"><button data-up="${i}" aria-label="Вверх">↑</button><button data-down="${i}" aria-label="Вниз">↓</button><button data-edit="${escapeHTML(x.id)}">Изменить</button><button data-del="${escapeHTML(x.id)}" class="danger">Удалить</button></div>${tab==='audio'?(x.url?`<audio controls preload="none" src="${escapeHTML(x.url)}"></audio>`:''):''}</article>`).join('')}</div>`;
  $('#add').onclick=()=>form(tab); panel.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>form(tab,arr.find(x=>x.id===b.dataset.edit))); panel.querySelectorAll('[data-del]').forEach(b=>b.onclick=()=>{if(confirm('Удалить эту запись из демо?'))commit({...data,[tab]:deleteEntry(arr,b.dataset.del)},tab);});
  panel.querySelectorAll('[data-up]').forEach(b=>{b.disabled=+b.dataset.up===0;b.onclick=()=>commit({...data,[tab]:moveItem(arr,+b.dataset.up,+b.dataset.up-1)},tab);}); panel.querySelectorAll('[data-down]').forEach(b=>{b.disabled=+b.dataset.down===arr.length-1;b.onclick=()=>commit({...data,[tab]:moveItem(arr,+b.dataset.down,+b.dataset.down+1)},tab);});
  if(tab!=='audio'){
   const section=document.createElement('details'); section.className='reading-preview';
   const summary=document.createElement('summary'); summary.textContent='Предпросмотр публикаций'; section.append(summary);
   for(const entry of arr){const title=document.createElement('h3');title.textContent=entry.title;section.append(title);for(const content of [entry.original,entry.text]){if(!content)continue;const p=document.createElement('p');p.textContent=content;section.append(p);}}
   panel.append(section);
  }
 }
 function form(tab,item={}){const panel=$('#panel');const isAudio=tab==='audio';panel.innerHTML=`<h2>${item.id?'Изменить':'Новая запись'}</h2><form id="entry"><label>Название<input name="title" required value="${escapeHTML(item.title||'')}"></label>${isAudio?`<label>Аудиофайл MP3, M4A или WAV<input name="file" type="file" accept=".mp3,.m4a,.wav,audio/*"></label><p class="hint">До 3 МБ. Файл останется в этом браузере.</p><audio id="preview" controls hidden></audio>`:`${tab==='translations'?'<label>Оригинал<textarea name="original" rows="7">'+escapeHTML(item.original||'')+'</textarea></label>':''}<label>${tab==='translations'?'Перевод':'Текст стихотворения'}<textarea name="text" id="bodyText" rows="10">${escapeHTML(item.text||'')}</textarea></label>${tab==='poems'?'<label>Импорт TXT — пустые строки разделяют строфы<input name="txt" type="file" accept=".txt,text/plain"></label>':''}` }<div class="form-actions"><button type="submit">Сохранить</button><button type="button" class="quiet" id="cancel">Отмена</button></div></form>`;
  $('#cancel').onclick=()=>show(tab); const file=$('input[name=file]'); if(file)file.onchange=async()=>{const f=file.files[0];if(!f)return;if(!validateAudio(f)){alert('Выберите MP3, M4A или WAV размером до 3 МБ.');file.value='';return}const preview=$('#preview');preview.src=URL.createObjectURL(f);preview.hidden=false;};
  const txt=$('input[name=txt]');if(txt)txt.onchange=async()=>{const f=txt.files[0];if(f)$('#bodyText').value=parsePoems(await f.text()).join('\n\n');};
  $('#entry').onsubmit=async e=>{e.preventDefault();const fd=new FormData(e.target);const record={...item,title:fd.get('title').trim()};if(!record.title){$('#notice').textContent='Укажите название.';return;} if(isAudio){const f=file.files[0];if(f){if(!validateAudio(f)){alert('Недопустимый аудиофайл.');return}try{record.url=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=reject;r.readAsDataURL(f)});}catch{$('#notice').textContent='Не удалось прочитать аудиофайл.';return;}}else if(!record.url){$('#notice').textContent='Выберите аудиофайл.';return;}}else{record.text=fd.get('text')||'';if(!record.text.trim()){$('#notice').textContent='Добавьте текст.';return;}if(tab==='translations')record.original=fd.get('original')||'';}commit({...data,[tab]:saveEntry(data[tab],record,tab==='poems'?'poem':tab==='translations'?'translation':'audio')},tab);};
 }
 function login(){document.body.innerHTML=`<main class="login"><p class="eyebrow">ЛОКАЛЬНЫЙ ДЕМО-РЕЖИМ</p><h1>Вход редактора</h1><p>Учебная авторизация, не защищает опубликованные данные.</p><form id="login"><label>Логин<input name="user" autocomplete="username" required></label><label>Пароль<input name="password" type="password" autocomplete="current-password" required></label><button>Войти</button><p id="error" role="alert"></p></form><small>Демо-доступ: admin / admin</small></main>`;$('#login').onsubmit=e=>{e.preventDefault();const f=new FormData(e.target);if(f.get('user')==='admin'&&f.get('password')==='admin'){sessionStorage.setItem('editor-auth','1');location.reload()}else $('#error').textContent='Неверный логин или пароль.';};}
 if(sessionStorage.getItem('editor-auth')==='1')render();else login();
}
