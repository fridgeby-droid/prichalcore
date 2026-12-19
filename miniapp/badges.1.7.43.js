const badgeUI=(()=>{
 const base='/api/achievements',req=(p,method='GET',body)=>api(base+p,{method,cache:'no-store',body:body&&JSON.stringify(body)}),
 num=n=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:2}),
 date=s=>s?new Date(s+(/Z|[+]\d\d:/.test(s)?'':'Z')).toLocaleString('ru-RU'):'Ещё не было',
 btn=(a,t)=>`<button type="button" class="btn secondary mini" data-act="${a}">${esc(t)}</button>`,
 options=(list,id)=>list.map(([k,v])=>`<option value="${esc(String(k))}" ${k==id?'selected':''}>${esc(v)}</option>`).join(''),
 meter=(v,t)=>`<progress value="${Math.max(0,Math.min(v,t))}" max="${t}"></progress>`,
 card=b=>b.secret&&!b.name?'<div class="award"><i>🔒</i>Секретное достижение</div>':`<div class="award" data-kind="${esc(b.rarity)}"><i>${b.url?`<img src="${esc(b.url)}" alt="">`:esc(b.icon)}</i><div><strong>${esc(b.name)}</strong><div class="small">${esc(b.rarity)} · +${b.xp} XP</div>${esc(b.description)}
 ${b.at?`<div class="small">${date(b.at)}${b.manual?' · вручную':''}</div>`:b.unit&&b.rule!='manual'?`<div class="small">${esc(b.unit)} · ${b.value==null?'—':num(b.value)} / ${num(b.target)}</div>${meter(+b.value,b.target)}`:''}</div></div>`;
 function mount(el,home,admin=false){
 el.classList.add('awards');
 let ver=0,data;
 const show=async(a='home')=>{
 const v=++ver,paint=s=>{if(v===ver&&el.isConnected)el.innerHTML=s};
 const nav=admin?btn('home','К конструктору'):`<h3>Достижения</h3><div class="awNav">${btn('home','Коллекция')}${btn('board','Рейтинг XP')}${permission('ranking.view')?btn('contest','Магазины'):''}${permission('badges.grant','edit')?btn('give','Наградить'):''}</div>`;
 paint(nav+'Загрузка…');
 try{
 if(a==='give'){
 const d=await req('/manual');
 paint(nav+(!d.people.length||!d.badges.length?'Нет доступных сотрудников или наград':`<form data-type="manual"><label>Сотрудник<select name="employee_id">${options(d.people.map(x=>[x.id,x.name]))}</select></label><label>Достижение<select name="badge">${options(d.badges.map(x=>[x.id+':'+x.revision,x.name+' · '+x.xp+' XP']))}</select></label><button class="btn">Выдать награду</button></form>`));return}
 if(admin){
 if(a==='home'){const d=await req('/admin');if(v!==ver)return;data=d;paint(settings(d))}
 else if(a.startsWith('edit'))paint(nav+editor(data,data.badges.find(b=>b.id==a.slice(4))));
 return}
 if(a==='board'){
 const d=await req('/board');
 paint(nav+(d.people||[]).map(x=>`<button class="awRow" data-act="person${x.id}"><b>${x.place||'—'}</b><span>${esc(x.name)}${x.mine?' · Вы':''}<small>${esc(x.level.name)}</small></span><b>${num(x.xp)} XP</b></button>`).join(''));return}
 if(a.startsWith('contest')){
 const d=await req('/contests'+(a.slice(7)?'?month='+a.slice(7):''));
 paint(nav+`<select aria-label="Месяц" data-month>${options(d.months.map(m=>[m,new Date(m+'T12:00').toLocaleDateString('ru-RU',{month:'long',year:'numeric'})]),d.month)}</select><p class="small">${d.current?'Предварительные результаты':'Итоги'} среди доступных магазинов с продажами</p>`+
 Object.entries({percent:'Выполнение плана, %',revenue:'Выручка, ₽',average:'Средний чек, ₽',checks:'Количество чеков'}).map(([k,t])=>`<details open><summary>${t}</summary>${d.rows.filter(x=>x[k]!=null).sort((x,y)=>y[k]-x[k]).map(x=>`<div class="awRow"><b>${['','🥇','🥈','🥉'][x.places[k]]||x.places[k]}</b><span>${esc(x.name)}</span>${num(x[k])}</div>`).join('')||'Нет доступных данных'}</details>`).join(''));return}
 const id=a.startsWith('person')?a.slice(6):home;
 const d=await req('/collection'+(id?'?employee_id='+Number(id):''));
 if(!d.enabled)return paint('');
 if(d.missing)return paint(nav+'Профиль не связан с сотрудником');
 paint(nav+`<div class="awLevel">${d.name?esc(d.name)+' · ':''}Уровень ${d.level.number}<h3>${esc(d.level.name)} · ${num(d.xp)} XP</h3>${d.level.next?meter(d.xp-d.level.start,d.level.next-d.level.start)+'До следующего уровня: '+num(d.level.next-d.xp)+' XP':'Высший уровень'}</div>
 <p class="small">${d.stale?'Обновление задерживается. ':''}Последний расчёт: ${date(d.updated)}</p>
 ${d.notifications?btn('sub'+(!d.subscribed),d.subscribed?'Отключить уведомления в Telegram':'Включить уведомления в Telegram'):''}
 <h4>История наград · ${d.history.length}</h4>${d.history.map(card).join('')||'Пока нет наград'}${d.pending.length?'<h4>Впереди</h4>'+d.pending.map(card).join(''):''}`)
 }catch(e){paint(nav+esc(e.message))}};
 el.onchange=e=>{if(e.target.hasAttribute('data-month'))show('contest'+e.target.value)};
 el.onclick=async e=>{
 const b=e.target.closest('[data-act]');if(!b)return;
 const a=b.dataset.act;
 if(a!=='refresh'&&!a.startsWith('sub'))return show(a);
 b.disabled=true;
 try{if(a==='refresh'){const r=await req('/admin/refresh','POST');alert('Новых наград: '+r.new)}
 else await req('/subscribe?on='+a.slice(3),'PUT');
 await show()}catch(err){alert(err.message)}finally{b.disabled=false}};
 el.onsubmit=async e=>{
 e.preventDefault();const f=e.target,b=f.querySelector('button'),fd=new FormData(f),p=Object.fromEntries(fd);
 b.disabled=true;
 try{
 switch(f.dataset.type){
 case 'manual':{
 const [id,rev]=p.badge.split(':');
 if(!confirm('Выдать награду? Выдача однократная.'))return;
 await req('/manual?employee_id='+p.employee_id+'&badge_id='+id+'&revision='+rev,'POST');alert('Награда выдана');break}
 case 'settings':await req('/admin','PUT',{enabled:!!p.enabled,notify:!!p.notify});break;
 case 'editor':
 if(p.file.size){const form=new FormData();form.append('file',p.file);p.image=(await uploadApi(base+'/admin/image',form)).image}
 else if(p.remove||!p.image)p.image=null;
 delete p.file;delete p.remove;
 for(const k of ['start','end'])p[k]=p[k]||null;
 await req('/admin/badge?badge_id='+f.dataset.id+'&revision='+f.dataset.rev,'PUT',{...p,xp:+p.xp,target:+p.target,active:!!p.active,secret:!!p.secret});break;
 }
 await show()
 }catch(err){alert(err.message)}finally{b.disabled=false}};
 return show()}
 const check=(name,label,on)=>`<label><input type="checkbox" name="${name}" ${on?'checked':''}> ${label}</label>`;
 function settings(d){return `<form data-type="settings">${check('enabled','Включить достижения',d.enabled)}${check('notify','Личные уведомления в Telegram',d.notify)}<p class="small">Первый расчёт учитывает всю доступную историю без рассылки.</p><button class="btn">Сохранить настройки</button></form>
 <p>Расчёт: ${date(d.updated)} · Проблемы с доставкой: ${d.problems}</p>${d.error?esc(d.error):''}
 <div class="awNav">${d.enabled?btn('refresh','Пересчитать')+btn('give','Наградить'):''}${btn('edit0','＋ Создать достижение')}</div>
 ${d.badges.map(b=>card(b)+`<div class="small">${b.active?'':'В архиве · '}${b.secret?'Секрет · ':''}${esc(d.rules[b.rule])} ${b.rule==='manual'?'':num(b.target)} ${btn('edit'+b.id,'Изменить')}</div>`).join('')}`}
 function editor(d,b={icon:'⭐',xp:100,active:true,target:1}){return `<form data-type="editor" data-id="${b.id||0}" data-rev="${b.revision||0}">
 <label>Название<input required maxlength="70" name="name" value="${esc(b.name||'')}"></label>
 <label>Описание<textarea required maxlength="240" name="description">${esc(b.description||'')}</textarea></label>
 <label>Значок<input required maxlength="12" name="icon" value="${esc(b.icon)}"></label>
 <input type="hidden" name="image" value="${b.image||''}">${b.image?check('remove','Убрать изображение',false):''}
 <label>Своя картинка до 5 МБ<input type="file" name="file" accept="image/png,image/jpeg,image/webp"></label>
 <label>Редкость<select name="rarity">${options(d.rarities.map(x=>[x,x]),b.rarity)}</select></label>
 <label>Условие<select name="rule">${options(Object.entries(d.rules),b.rule)}</select></label>
 <label>Порог (для ручной выдачи не учитывается)<input name="target" type="number" required min="1" max="1000000000000" value="${b.target}"></label>
 <label>Очки XP<input name="xp" type="number" required min="1" max="10000" value="${b.xp}"></label>
 <label>Выдавать с<input type="date" name="start" value="${b.start||''}"></label><label>По включительно<input type="date" name="end" value="${b.end||''}"></label>
 <small>Даты ограничивают выдачу. Расчёт учитывает всю историю. Выданные награды сохраняются.</small>
 ${check('secret','Секретное достижение',b.secret)}${check('active','Активно (снимите для архива)',b.active)}
 <button class="btn">Сохранить достижение</button></form>`}
 return {profile:id=>mount(document.getElementById('badgePanel'),id),admin:()=>{adminFrame('badges','<div class="card" id="badgeAdmin"></div>');return mount(document.getElementById('badgeAdmin'),null,true)}}
})();
