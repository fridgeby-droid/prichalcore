const webAPI='https://prichalcore.bothost.tech/api/web'
const management=new Set(['admin','leader','operations_director','manager'])
let webBrand='',leaving=false
Object.assign(PAGE_META,{
 cash:{label:'Инкассация',icon:'₽'},mentoring:{label:'Наставничество',icon:'◎'},
 plans:{label:'План-факт',icon:'▥'},ratings:{label:'Рейтинг',icon:'☆'},broadcasts:{label:'Рассылки',icon:'✉'}
})
function webPages(){
 const pages=navPages()
 const optional=['cash','mentoring','plans','ratings','broadcasts'].filter(k=>
   state.user.module_states?.[k]===true && (!['cash','broadcasts'].includes(k)||management.has(state.user.role)))
 return ['dashboard',...pages,...optional,'profile']
}
function isRemembered(){try{return localStorage.getItem('core.remember')==='yes'}catch{return false}}
function setRemembered(on){try{if(on)localStorage.setItem('core.remember','yes');else localStorage.removeItem('core.remember')}catch{}}
function webEnd(){
 setRemembered(false)
 if(leaving)return
 leaving=true
 state.token=''
 document.body.replaceChildren()
 location.reload()
}
async function coreFetch(path,options={}){
 if(typeof path!=='string'||!path.startsWith('/api/')||!state.token)throw Error('Недоступный адрес Core')
 const url=new URL(webAPI+path)
 if(!url.pathname.startsWith('/api/web/api/'))throw Error('Неверный путь')
 const token=state.token
 let response
 try{response=await fetch(url,{...options,credentials:'omit',redirect:'error',cache:'no-store'})}
 catch(e){if(e.name==='AbortError')throw e;throw Error('Нет связи с Core. Проверьте подключение.')}
 if(response.status===401&&state.token===token)webEnd()
 return response
}
async function enterWorkspace(token,brand){
 state.token=token;webBrand=brand
 try{
  await auth()
  document.getElementById('coreCSS').media='all'
  document.getElementById('deskCSS').media='all'
  document.getElementById('signinCSS').disabled=true
  document.getElementById('root').replaceChildren()
  document.getElementById('desk').hidden=false
  window.scrollTo(0,0)
 }catch(e){
  document.getElementById('root').innerHTML=`<main class="form"><h2>Не удалось открыть Core</h2><p>${esc(e.message)}</p><button onclick="webEnd()">Войти снова</button></main>`
 }
}
function botNotice(){
 alert('Запрос передан в Telegram. Отправьте файл в личный чат с ботом Причал Core, затем обновите раздел на сайте.')
}
async function webLogout(){
 if(!confirm('Выйти из Причал Core?'))return
 try{
  const r=await fetch(webAPI+'/logout',{credentials:'include',method:'POST',headers:{Authorization:'Bearer '+state.token},redirect:'error',signal:coreTimeout(8000)})
  if(!r.ok&&r.status!==401)throw Error()
 }catch{alert('Сервер не подтвердил выход. Локальный сеанс будет закрыт.')}
 webEnd()
}
async function webDevices(id){
 if(id&&!confirm('Завершить выбранные сеансы?'))return
 try{
  const request=async (path,body)=>{
   const response=await fetch(webAPI+'/sessions'+path,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+state.token,'Content-Type':'application/json'},body:body&&JSON.stringify(body),cache:'no-store',redirect:'error',signal:coreTimeout(15000)})
   if(response.status===401)webEnd()
   if(!response.ok)throw Error('Не удалось обновить сеансы')
   return response.json()
  }
  if(id)await request('/revoke',{id})
  const rows=await request('')
  const date=v=>new Date(v).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'short'})
  closeWorkSheet()
  showSheet(`<h3>Устройства</h3><div class="small">Активные входы на сайт · местное время</div>${rows.map(s=>`<div class="device"><div><b>${esc(s.device)}</b><div class="small">${s.started?'Вход '+date(s.started)+' · ':''}до ${date(s.expires)}</div></div>${s.current?'<span class="pill">Этот сеанс</span>':`<button class="btn mini secondary" onclick="webDevices('${s.id}')">Завершить</button>`}</div>`).join('')}${rows.length>1?`<button class="btn danger" onclick="webDevices('others')">Выйти на остальных устройствах</button>`:''}<button class="btn secondary" onclick="closeWorkSheet()">Закрыть</button>`)
 }catch(e){flash(e.message,'error')}
}
function webPassword(){
 closeWorkSheet()
 showSheet(`<form id="updateWeb"><h3>Изменить пароль</h3>
 <label>Текущий пароль<input type="password" autocomplete="current-password" required name="old"></label>
 <label>Новый пароль<input type="password" minlength="12" maxlength="256" autocomplete="new-password" required name="next" placeholder="Не менее 12 символов"></label>
 <label>Подтверждение<input type="password" autocomplete="new-password" required name="again"></label>
 <p role="alert"></p><button class="btn">Сохранить</button>
 <button class="btn secondary" type="button" onclick="closeWorkSheet()">Отмена</button></form>`)
 const f=document.getElementById('updateWeb')
 f.onsubmit=async ev=>{
  ev.preventDefault()
  const err=f.querySelector('p'),btn=f.querySelector('button')
  if(f.next.value!==f.again.value){err.textContent='Пароли не совпадают';return}
  btn.disabled=true
  try{
   const r=await fetch(webAPI+'/password',{credentials:'include',method:'POST',headers:{Authorization:'Bearer '+state.token,'Content-Type':'application/json'},body:JSON.stringify({password:f.old.value,new_password:f.next.value}),redirect:'error'})
   if(r.status===401)return webEnd()
   const x=await r.json()
   if(!r.ok)throw Error(x.detail)
   setRemembered(false);state.token=x.token;invalidateDataCache();closeWorkSheet();flash('Пароль изменён')
  }catch(e){err.textContent=e.message}
  finally{btn.disabled=false}
 }
}
window.addEventListener('pageshow',e=>{if(e.persisted)webEnd()})
document.addEventListener('visibilitychange',async()=>{
 if(!document.hidden&&state.token&&!leaving){
  try{
   const user=await (await coreFetch('/api/auth/me',{headers:{Authorization:'Bearer '+state.token}})).json()
   if(user.id&&JSON.stringify(user)!==JSON.stringify(state.user)){
    invalidateDataCache();state.user=user;state.stores=user.stores;renderNav();closeWorkSheet();await go('dashboard',{refresh:true})
   }
  }catch{}
 }
})

function quickPages(){return [...new Set(['dashboard','orders','work_schedule','tasks',...webPages()])].filter(k=>webPages().includes(k)).slice(0,4)}
function webIcon(page,fallback){
 const i=['dashboard','orders','work_schedule','shifts','tasks','inspections','employees','knowledge','testing','telegram_delivery','admin','profile'].indexOf(page)
 return i<0?fallback:icon(i)
}
const paths=['M3 10L12 3 21 10V21H15V14H9V21H3Z','M4 7H20V21H4ZM8 10V6a4 4 0 0 1 8 0v4','M3 5H21V21H3ZM3 10H21M8 3V7M16 3V7M8 15H10M14 15H16','M3 7H21L17 3M21 17H3L7 21','M20 12V21H3V4H14M8 11L12 15 22 4','M9 5H5V21H19V5H15M9 3H15V7H9ZM9 14L11 16 15 12','M2 21V19Q2 14 9 14T16 19V21M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M17 4Q23 7 17 10M18 14Q22 15 22 21','M12 6Q7 3 2 5V20Q7 18 12 21Q17 18 22 20V5Q17 3 12 6V21','M2 9L12 4 22 9 12 14ZM6 12V17Q12 21 18 17V12M22 9V16','M2 11L22 3 18 21 10 15 17 9 7 14Z','M12 2V5M12 19V22M2 12H5M19 12H22M5 5L7 7M17 17L19 19M5 19L7 17M17 7L19 5M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0','M4 21Q4 14 12 14T20 21M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0','M4 6H20M4 12H20M4 18H20','M9 6L15 12 9 18','M4 17L6 14V9a6 6 0 1 1 12 0v5l2 3ZM10 20Q12 22 14 20','M5 12H19M12 5V19','M5 5L19 19M19 5L5 19']
const icon=i=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[i]}"/></svg>`

function coreTimeout(ms){
 if(typeof window.AbortSignal?.timeout==='function')return AbortSignal.timeout(ms)
 const c=new AbortController()
 setTimeout(()=>c.abort(),ms)
 return c.signal
}

function filterSections(q){
 const buttons=document.querySelectorAll('#nav [data-page]')
 let count=0
 for(const b of buttons){
  const show=PAGE_META[b.dataset.page].label.toLowerCase().includes(q.trim().toLowerCase())
  b.classList.toggle('not-found',!show)
  if(show)count++
 }
 document.getElementById('noSection').hidden=!!count
}
function shortcuts(){
 const pages=webPages()
 const items=['orders','work_schedule','tasks','shifts','inspections','employees'].filter(k=>pages.includes(k)).slice(0,4)
 return items.length?`<div class="shortcuts">${items.map(k=>`<button onclick="go('${k}')"><span>${webIcon(k)}</span>${PAGE_META[k].label}</button>`).join('')}</div>`:''
}
