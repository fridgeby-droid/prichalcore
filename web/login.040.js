(()=>{
const $=s=>document.querySelector(s),root=$('#root')
const brand=`<div class="brand"><svg viewBox="0 0 40 40"><rect width="40" height="40" rx="13" fill="#9de9ca"/><path d="M7 24Q10 21 14 24T21 24T28 24T34 24M7 30Q10 27 14 30T21 30T28 30T34 30" fill="none" stroke="#103c36" stroke-width="2.6"/><path d="M12 19L20 6V19ZM22 10L29 19H22Z" fill="#103c36"/></svg><div>Причал <span>Core</span></div></div>`
const API=webAPI
let token='',epoch=0
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const roles={admin:'Администратор',seller:'Продавец',manager:'Управляющий',mentor:'Наставник',operations_director:'Операционный директор',leader:'Руководитель'}
async function api(path,body){
 let r
 try{r=await fetch(API+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:body?JSON.stringify(body):undefined,cache:'no-store',redirect:'error',credentials:'include',signal:coreTimeout(30000)})}
 catch(e){
  if(['TimeoutError','AbortError'].includes(e.name))throw Error('Core не ответил за 30 секунд. Проверьте связь ниже.')
  throw Error('Браузер не получил ответ на вход. Нажмите «Проверить связь» ниже.')
 }
 if(r.status>=500)throw Error('Ошибка сервера при входе: HTTP '+r.status+'. Проверьте журнал Bothost.')
 if(!r.headers.get('content-type')?.includes('application/json'))throw Error('Вместо ответа API получена другая страница. HTTP '+r.status)
 if(!r.ok){const x=await r.json().catch(()=>({}));if(r.status===401&&token)login();throw Error(typeof x.detail==='string'?x.detail:'Ошибка Core: '+r.status)}
 return r.json()
}
const newFields=`<label>Новый пароль<input type="password" id="newPwd" minlength="12" maxlength="256" required autocomplete="new-password" placeholder="Не менее 12 символов"></label><label>Повторите пароль<input type="password" required id="repeat" autocomplete="new-password"></label>`
const oldField=`<input type="password" id="pwd" required maxlength="256" autocomplete="current-password">`
const err=`<p role="alert" class="err"></p>`
function login(){
 epoch++;token=''
 if(!['https://core.prichal59.ru','https://prichalcore.bothost.tech'].includes(location.origin)){
  root.innerHTML='<main class="form"><h2>Причал Core</h2>Для входа нужен защищённый адрес сайта.<a href="https://core.prichal59.ru/">Открыть https://core.prichal59.ru</a></main>'
  return
 }
 root.innerHTML=`<div class="login"><div class="bay">${brand}<h1>Управление<br>сетью магазинов</h1></div><div class="form">${brand}<h1>Вход в Причал Core</h1><form><label>Логин или телефон<input id="identifier" maxlength="64" required autocomplete="username" autocapitalize="off" placeholder="Логин или +7 (___) ___-__-__"></label><label>Пароль${oldField}</label><label class="remember"><input type="checkbox" id="remember">Запомнить на 7 дней</label><small>Только на личном устройстве</small><div class="stack" id="extra" hidden></div>${err}<button class="primary">Войти</button></form><button type="button" id="probe">Проверить связь</button><div id="result" role="status"></div><details><summary>Забыли пароль?</summary>Попросите администратора выдать временный пароль в карточке сотрудника → «Вход на сайт». Введите его здесь и задайте новый пароль в течение 24 часов.</details><small>Причал Core Web · v0.4.0</small></div></div>`
 $('form').onsubmit=submit
 $('#probe').onclick=checkConnection
}
async function checkConnection(){
 const result=$('#result'),button=$('#probe')
 button.disabled=true
 result.textContent='Проверяем доступ к веб-API…'
 const check=path=>fetch(API+path,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',credentials:'omit',cache:'no-store',redirect:'error',signal:coreTimeout(10000)})
 try{
  const response=await check('/probe')
  if(response.status===404){result.textContent='Связь с веб-API есть. Проверка таблиц доступна с Core 1.7.35.';return}
  if(!response.ok){result.textContent='Веб-API доступен. Ошибка проверки базы: HTTP '+response.status+'. Проверьте журнал Bothost.';return}
  const info=await response.json()
  result.textContent=info.ok?'Core '+info.version+': связь и таблицы входа доступны.':'Неожиданный ответ API.'
 }catch(e){
  result.textContent=['TimeoutError','AbortError'].includes(e.name)?'Тайм-аут проверки.':'Браузер не получил ответ веб-API. Возможна блокировка междоменного запроса или ошибка сети.'
 }finally{
  button.disabled=false
  if(location.origin==='https://core.prichal59.ru'){
   const a=document.createElement('a');a.href='https://prichalcore.bothost.tech/web/';a.textContent='Прямой вход на сервере (с 1.7.35)'
   result.append(document.createElement('br'),a)
  }
 }
}
async function submit(ev){
 ev.preventDefault()
 const button=ev.target.querySelector('button.primary'),version=epoch
 button.disabled=true;$('.err').textContent=''
 try{
 const data={remember:$('#remember').checked?'yes':'no',password:$('#pwd').value}
 if($('#identifier'))data.identifier=$('#identifier').value
 if($('#newPwd')){
 if($('#newPwd').value!==$('#repeat').value)throw Error('Пароли не совпадают')
 data.new_password=$('#newPwd').value
 }
 const x=await api(token?'/password':'/login',data)
 if(version!==epoch)return
 if(x.change_required){
 $('#extra').hidden=false
 $('#extra').innerHTML='<div class="hint">Перед первым входом замените временный пароль.</div>'+newFields
 $('#identifier').readOnly=true;$('#pwd').readOnly=true
 button.textContent='Сменить пароль и войти'
 $('#extra').insertAdjacentHTML('beforeend','<button type="button" onclick="location.reload()">Назад</button>')
 $('#newPwd').focus();return
 }
 setRemembered(data.remember==="yes")
 token=x.token
 root.innerHTML='<div class="card">Загружаем профиль…</div>'
 await enterWorkspace(token,brand)
 }catch(e){if($('.err'))$('.err').textContent=e.message}
 finally{button.disabled=false}
}

async function start(){
 login()
 if(!$('#identifier')||!isRemembered())return
 root.innerHTML='<main class="form">Проверяем сохранённый вход…</main>'
 try{
   const x=await api('/resume',{})
   await enterWorkspace(x.token,brand)
 }catch{
   setRemembered(false)
   login()
   $('.err').textContent='Не удалось восстановить вход. Войдите заново.'
 }
}
start()
})()