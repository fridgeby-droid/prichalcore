async function webPanel(id,action='info') {
 const panel=document.getElementById('webPanel')
 const body={user_id:document.getElementById('empUser').value,login:document.getElementById('webLogin')?.value}
 if(action!=='info'&&!confirm({issue:'Выдать временный пароль? Предыдущий пароль и все веб-сеансы перестанут действовать.',revoke:'Завершить все сеансы сайта?',disable:'Отключить доступ на сайт?'}[action]))return
 panel.querySelectorAll('button').forEach(b=>b.disabled=true)
 try {
  const x=await api('/api/admin-center/web/'+id+'/'+action,{method:'POST',body:JSON.stringify(body)})
  if(action==='info'){
    panel.innerHTML='<h4>Вход на сайт</h4><div class="small">Сначала сохраните изменения карточки. '+(x.phone_ready?'Можно входить по номеру из карточки.':'Вход по телефону недоступен. Проверьте формат и дубли номеров.')+'</div>'+
    field('Логин','<input id="webLogin" autocomplete="off" value="'+esc(x.login)+'">')+
    '<button class="btn" onclick="webPanel('+id+',\'issue\')">'+(x.login?'Сбросить пароль и сохранить логин':'Выдать временный пароль')+'</button>'+
    (x.login?'<button class="btn secondary" onclick="webPanel('+id+',\'revoke\')">Завершить веб-сеансы</button><button class="btn danger" onclick="webPanel('+id+',\'disable\')">Отключить вход на сайт</button>':'')
  }else{
    panel.innerHTML=x.temporary?'<b>Логин: '+esc(x.login)+'</b><p>Временный пароль на 24 часа. Показывается один раз:</p><input readonly style="user-select:text" value="'+esc(x.temporary)+'"><button class="btn secondary" onclick="webPanel('+id+')">Скрыть пароль</button>':'<b>Готово</b><button class="btn secondary" onclick="webPanel('+id+')">Настройки входа</button>'
  }
 }catch(e){alert(e.message)}
 finally{panel.querySelectorAll('button').forEach(b=>b.disabled=false)}
}
