const Ops=(()=>{
const base='/api/operations',num=(v,s='')=>v==null?'—':Number(v).toLocaleString('ru-RU',{maximumFractionDigits:1})+s,
rub=v=>num(v,' ₽'),pct=v=>num(v,'%'),date=x=>x?new Date(/Z$|[+-]\d\d:\d\d$/.test(x)?x:x+'Z').toLocaleString('ru-RU',{timeZone:'Asia/Yekaterinburg',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'нет данных',
action=(a,t)=>`<button type="button" data-do="${a}">${esc(t)}</button>`,
labels={revenue:'Выручка',checks:'Чеки',average:'Средний чек'},
fields={address:'Адрес',phone:'Телефон',hours:'Режим работы',notes:'Примечания',equipment:'Оборудование',repairs:'История ремонтов'},
statuses={new:'Новая',skipped:'Пропуск',comment_only:'Только комментарий',accepted:'Принята',cancelled:'Отменена',open:'Открыто',resolved:'Устранено',closed:'Закрыто'},
alerts=r=>[r.review==='Разобрано'?'':r.sales?.hint,r.repairs?'Открыто ремонтов: '+r.repairs:'',r.tasks?'Просрочено задач: '+r.tasks:'',r.violations?'Открыто нарушений: '+r.violations:'',r.missing?.length?'Нет заявки: '+r.missing.join(', '):''].filter(Boolean),
kv=(k,v)=>`<div class="opPair"><span>${esc(k)}</span><strong>${esc(v??'—')}</strong></div>`,
tiles=items=>`<div class="opTiles">${items.map(([k,v])=>`<div><small>${esc(k)}</small><strong>${esc(v)}</strong></div>`).join('')}</div>`,
diff=m=>m?Object.entries(m.change).map(([k,v])=>`<span class="${m.drops.includes(k)?'opWarn':''}">${labels[k]} ${+v>0?'+':''}${pct(v)}</span>`).join(''):'',
sales=m=>!m?'':tiles([['Сегодня',rub(m.today?.revenue)],['Вчера',rub(m.yesterday?.revenue)],['За месяц',rub(m.month)],['Прогноз',rub(m.forecast)],['План',rub(m.plan)],['Выполнение',pct(m.percent)],['Средний чек сегодня',rub(m.today?.average)],['Чеков сегодня',num(m.today?.checks)]])+`<p>Дней с данными в месяце: ${m.days}. Вчера к среднему за тот же день недели (${m.sample}):</p><div class="opDiff">${diff(m)||'Недостаточно данных'}</div>`;
function inbox(){
 const box=document.querySelector('#opHome [data-inbox]');if(!box)return;
 const pages=navPages(),items=Object.entries(state.navBadges||{}).filter(([k,n])=>n>0&&pages.includes(k));
 box.innerHTML=items.map(([k,n])=>action(k,PAGE_META[k].label+' · '+n)).join('')||'Новых уведомлений нет';
 document.querySelector('#opHome [data-do=inbox]').textContent='Уведомления · '+items.reduce((n,x)=>n+Number(x[1]),0)
}
function home(){
 const box=document.getElementById('opHome');if(!box)return;
 const manage=permission('ops.view'),pages=navPages(),relevant=Object.entries(state.navBadges||{}).filter(([k,n])=>n>0&&pages.includes(k));
 const shortcuts=(manage?['network','tasks','inspections','orders']:['work_schedule','orders','shifts','tasks','testing']).filter(k=>pages.includes(k));
 box.innerHTML=`<div class="opBar">${shortcuts.map(k=>action(k,PAGE_META[k].label)).join('')}${action('inbox','Уведомления · '+relevant.reduce((n,x)=>n+Number(x[1]),0))}</div>
 <div data-inbox hidden>${relevant.map(([k,n])=>action(k,PAGE_META[k].label+' · '+n)).join('')||'Новых уведомлений нет'}</div>${manage?'<div data-pulse></div>':''}`;
 box.onclick=e=>{const a=e.target.closest('[data-do]')?.dataset.do;if(!a)return;if(a==='inbox'){let i=box.querySelector('[data-inbox]');i.hidden=!i.hidden}else go(a)};
 if(manage)load(box.querySelector('[data-pulse]'),true)
}
function summary(d,el){
 const rows=d.stores.filter(r=>r.sales),sum=key=>{const a=rows.map(r=>key==='today'||key==='yesterday'?r.sales[key]?.revenue:r.sales[key]).filter(x=>x!=null);return a.length&&a.length===rows.length?a.reduce((s,x)=>s+Number(x),0):null};
 const fact=sum('month'),plan=sum('plan');
 const checks=rows.reduce((n,r)=>n+(r.sales.today?.checks||0),0),gross=sum('today');
 const avg=checks&&gross!=null?gross/checks:null;
 const values={avg_check:rub(avg),revenue_month:rub(fact),plan_fact:pct(plan&&fact!=null?100*fact/plan:null)};
 if(el.isConnected)document.querySelectorAll('[data-live]').forEach(x=>x.textContent=values[x.dataset.live]);
 
 return `<div class="opHero"><small>ТОРГОВЫЙ ДЕНЬ · ${d.day.split('-').reverse().join('.')} · ТОЧЕК: ${d.stores.length}</small>
 <h2>Требуют внимания: ${d.stores.filter(r=>alerts(r).length).length}</h2>${rows.length?tiles([['Сегодня',rub(gross)],['Чеков сегодня',num(gross==null?null:checks)],['Средний чек сегодня',rub(avg)],['Вчера',rub(sum('yesterday'))],['За месяц',rub(fact)],['Прогноз',rub(sum('forecast'))],['План',rub(plan)],['Выполнение',pct(plan&&fact!=null?100*fact/plan:null)],['Осталось',rub(plan&&fact!=null?Math.max(0,plan-fact):null)]]):''}
 <small>${rows.length?'Финансы: '+rows.length+' из '+d.stores.length+' · Синхронизация AI: '+date(d.sync)+(d.stale?' · Проверьте актуальность данных':''):''}</small></div>`
}
function row(r){
 return `<button class="opShop" data-do="store${r.id}"><strong>${esc(r.name)} ›</strong>${r.review?kv("Разбор",r.review):""}
 ${r.shift?`<p>По графику: ${esc(r.shift.join(', ')||'нет назначения')}</p>`:''}
 ${r.sales?`<div class="opPair">Сегодня <b>${rub(r.sales.today?.revenue)}</b></div><div class="opPair">За месяц <b>${rub(r.sales.month)} · ${pct(r.sales.percent)}</b></div><div class="opDiff">${diff(r.sales)}</div>`:''}
 ${r.inspection?`<small>Проверка · ${date(r.inspection.at)} · ${num(r.inspection.score)}</small>`:''}
 ${alerts(r).map(t=>`<div class="opWarn">${esc(t)}</div>`).join('')}</button>`
}
function options(c){
 if(!c)return '';
 return `<details><summary>Автоконтроль продаж</summary><form data-form="rules">
 <label>Снижение от, % <input type="number" name="drop" min="5" max="90" required value="${c.drop}"></label>
 <label><input type="checkbox" name="notify" ${c.notify?'checked':''}> Сообщать управляющим в Telegram</label>
 <label><input type="checkbox" name="tasks" ${c.tasks?'checked':''}> Создавать задачу на 24 часа для управляющих</label>
 <p>Вчерашняя выручка, средний чек и число чеков сравниваются с тем же днём недели за шесть недель. Нужно минимум три дня с продажами. Одна задача на точку и день.</p><button>Сохранить правила</button></form></details>`
}
function chart(points,metric='revenue'){
 if(!points?.length)return '';
 const high=Math.max(1,...points.map(x=>Number(x.values?.[metric]||0)));
 const fmt=x=>metric==='checks'?num(x):rub(x);
 const shown=points.filter(x=>x.values);
 return `<section class="opTrend"><strong>Последние 14 завершённых дней</strong>
 <div class="opBar">${Object.entries(labels).map(([k,v])=>action('trend'+k,(metric===k?'✓ ':'')+v)).join('')}</div>
 <div class="opBars">${points.map((x,i)=>`<button type="button" data-do="bar${i}" aria-label="${x.date}: ${fmt(x.values?.[metric])}" title="${x.date}: ${fmt(x.values?.[metric])}"><i style="height:${x.values?Math.max(1,100*Number(x.values[metric])/high):0}%;"></i><small>${x.date.slice(8)}</small></button>`).join('')}</div>
 <div class="opPair" data-value>${shown.length?esc('Максимум · '+fmt(high)):'Нет данных'}<small>Дней с данными: ${shown.length}/14</small></div></section>`
}
function journal(r,p){
 const entries=p.journal||[],assets=entries.filter(x=>x.kind==='asset');
 const types={asset:'Оборудование',repair:'Ремонты',review:'Разбор продаж'};
 return Object.entries(types).map(([kind,t])=>{
 const rows=entries.filter(x=>x.kind===kind);
 const review=kind==='review',repair=kind==='repair';
 if(review&&!r.sales?.hint&&!rows.length)return '';
 const create=p.edit&&(!review||(r.sales?.hint&&!rows.some(x=>x.day===p.previous)));
 const total=rows.reduce((s,x)=>s+Number(x.cost||0),0);
 return `<details data-journal="${kind}"><summary>${t} · ${rows.length}</summary>
 ${repair&&total?kv('Указанные расходы',rub(total)):''}
 ${rows.map(x=>`<article class="opLog"><small>${esc(x.day)} · ${x.closed?(kind==='asset'?'Списано':'Завершено'):(kind==='asset'?'На учёте':'В работе')}</small>
 <h4>${esc(x.title)}</h4>${x.asset?kv('Оборудование',assets.find(a=>a.id===x.asset)?.title):''}
 ${x.signal?`<p>${esc(x.signal)}</p>`:''}<p>${esc(x.detail)}</p>${x.cost!=null?kv('Сумма',rub(x.cost)):''}
 ${x.closed?`<small>${date(x.finished)}</small>`:p.edit?action('close'+x.id,kind==='asset'?'Списать':'Завершить'):''}</article>`).join('')}
 ${create?`<form data-form="journal"><input type="hidden" name="kind" value="${kind}">
 <label>${review?'Причина отклонения':repair?'Что ремонтируем':'Наименование'}<input name="title" required maxlength="150"></label>
 <label>Дата<input type="date" name="day" required value="${review?p.previous:p.date}" max="${p.date}" ${review?'readonly':''}></label>
 ${repair?`<label>Привязать к оборудованию<select name="asset"><option value="">Без привязки</option>${assets.filter(x=>!x.closed).map(x=>`<option value="${x.id}">${esc(x.title)}</option>`).join('')}</select></label>`:''}
 ${review?'':'<label>Сумма, ₽<input type="number" step="0.01" min="0" name="cost"></label>'}
 <label>${review?'Что предпримем':'Подробности'}<textarea maxlength="1200" name="detail"></textarea></label>
 <button>Добавить запись</button></form>`:!rows.length?'Нет записей':''}</details>`
 }).join('')
}

function details(r,p){
 const list=(k,t,fn)=>p[k]?`<details><summary>${t} · ${p[k].length}</summary>${p[k].map(fn).join('')||'Нет записей'}</details>`:'';
 return action('back','← Все точки')+`<h2>${esc(p.name)}</h2>${alerts(r).map(t=>`<p class="opWarn">${esc(t)}</p>`).join('')}${sales(r.sales)}${chart(r.sales?.trend)}${journal(r,p)}
 <section>${Object.entries(fields).map(([k,l])=>kv(l,p.fields[k]||'—')).join('')}
 ${p.edit?`<details><summary>Изменить паспорт</summary><form data-form="edit">
 ${Object.entries(fields).map(([k,l])=>`<label>${l}<textarea name="${k}" rows="${['notes','equipment','repairs'].includes(k)?4:1}">${esc(p.fields[k])}</textarea></label>`).join('')}
 <button>Сохранить паспорт</button></form></details>`:''}</section>
 ${list('staff','Сотрудники',x=>kv(x.name,({seller:'Продавец',manager:'Управляющий',mentor:'Наставник'})[x.position]||x.position))}
 ${list('schedule','График · 7 дней',x=>kv(x.day.split('-').reverse().join('.')+(x.shift==='day'?' · день':' · ночь'),x.name))}
 ${list('orders','Последние заявки',x=>kv('#'+x.id+' · '+date(x.at)+' · '+x.name,statuses[x.status]||x.status))}
 ${list('reviews','Проверки',x=>kv(date(x.at),num(x.score)))}
 ${list('issues','Нарушения',x=>kv(date(x.at)+' · '+x.title,statuses[x.status]||x.status))}
 <details open><summary>Фотографии и документы</summary>
 ${p.files.map(x=>`<div class="opPair">${x.url?`<a target="_blank" rel="noopener noreferrer" href="${esc(x.url)}">${x.pdf?'PDF · ':`<img loading="lazy" width="72" alt="" src="${esc(x.url)}">`}${esc(x.name)}</a>`:esc(x.name)}${p.edit?action('detach'+x.token,'Открепить'):''}</div>`).join('')||'Нет файлов'}
 ${p.edit?'<form data-form="file"><label>Фото или PDF до 10 МБ<input type="file" name="file" required accept="image/png,image/jpeg,image/webp,application/pdf"></label><button>Прикрепить</button></form>':''}</details>`
}
async function load(el,brief=false){
 let metric='revenue',sort='alerts',d,selected,p,only=false,q='',seq=0;
 const get=async()=>{const response=await api(base,{cache:'no-store'});if(!Array.isArray(response?.stores))throw Error('Нет сводки');return response};
 const write=(url,method,v)=>api(base+url,{method,body:v&&JSON.stringify(v)});
 const draw=()=>{
  const rows=d.stores.filter(r=>(!only||alerts(r).length)&&r.name.toLowerCase().includes(q.toLowerCase()));
  el.querySelector('.opList').innerHTML=rows.sort((a,b)=>{
   const key=r=>sort==='alerts'?alerts(r).length:sort==='percent'?r.sales?.percent:r.sales?.today?.revenue;
   return (key(b)??-1)-(key(a)??-1)
  }).map(row).join('')||'Нет подходящих магазинов'
 };
 const main=()=>{
  selected=null;
  el.innerHTML=summary(d,el)+(brief?action('network','Открыть сеть и паспорта →'):`<div class="opBar">${action('reload','Обновить')+ (d.rules?action('sync','Загрузить из AI'):'')}</div>
  ${options(d.rules)}<p class="small">По графику — плановая смена. Изменения в процентах — вчера к тому же дню недели. Прочерк — неполные или недоступные данные.</p>
  <input type="search" placeholder="Найти магазин" aria-label="Найти магазин" value="${esc(q)}">
  <div class="opBar">${[['alerts','По проблемам'],['sales','По выручке'],['percent','По плану']].map(([k,v])=>action('sort'+k,(sort===k?'✓ ':'')+v)).join('')}</div>
  <label><input type="checkbox" data-filter ${only?'checked':''}> Только с отклонениями</label><div class="opList"></div>`);
  if(!brief)draw()
 };
 const open=async r=>{
  const v=++seq,card=await api(base+'/stores/'+r.id,{cache:'no-store'});
  if(v!==seq||!el.isConnected)return;
  metric='revenue';selected=r;p=card;el.innerHTML=details(r,p);window.scrollTo(0,0)
 };
 async function updateLog(r,k){
  d=await get();
  if(selected!==r||!el.isConnected)return;
  await open(d.stores.find(x=>x.id===r.id));
  const section=el.querySelector('[data-journal="'+k+'"]');
  if(section){section.open=true;section.scrollIntoView?.({block:'start'})}
 }
 el.oninput=e=>{if(e.target.type==='search'){q=e.target.value;draw()}};
 el.onchange=e=>{if(e.target.hasAttribute('data-filter')){only=e.target.checked;draw()}};
 el.onclick=async e=>{
  const b=e.target.closest('[data-do]');if(!b)return;
  const a=b.dataset.do;e.stopPropagation();b.disabled=true;
  try{
   if(a.startsWith('sort')){sort=a.slice(4);main();return}
   if(a.startsWith('trend')){metric=a.slice(5);el.querySelector('.opTrend').outerHTML=chart(selected.sales.trend,metric);return}
   if(a.startsWith('bar')){
    const point=selected.sales.trend[Number(a.slice(3))];
    el.querySelector('[data-value]').textContent=point.date.split('-').reverse().join('.')+' · '+labels[metric]+': '+(point.values?num(point.values[metric],metric==='checks'?'':' ₽'):'Нет данных');
    return
   }
   if(a.startsWith('close')){
    const r=selected,k=b.closest('[data-journal]').dataset.journal;
    if(confirm(k==='asset'?'Списать оборудование?':'Завершить запись?')){
     await write('/stores/'+r.id+'/journal/'+a.slice(5)+'/close','PUT');
     await updateLog(r,k)
    }
    return
   }
   if(a==='network'){go('network');return}
   if(a==='back'){main();return}
   if(a.startsWith('store')){await open(d.stores.find(r=>r.id===Number(a.slice(5))));return}
   if(a.startsWith('detach')){
    if(confirm('Открепить файл от паспорта?')){await write('/stores/'+selected.id+'/files/'+a.slice(6),'DELETE');await open(selected)}
    return
   }
   if(a==='sync')await write('/refresh','POST');
   d=await get();main()
  }catch(err){flash(err.message,'error')}finally{b.disabled=false}
 };
 el.onsubmit=async e=>{
  e.preventDefault();const f=e.target,b=f.querySelector('button'),fd=new FormData(f);
  b.disabled=true;
  try{
   if(f.dataset.form==='rules'){
    await write('/rules','PUT',{drop:Number(fd.get('drop')),notify:fd.has('notify'),tasks:fd.has('tasks')});
    d=await get();main()
   }else{
    const r=selected;
    if(f.dataset.form==='journal'){
     const item=Object.fromEntries(fd);
     await write('/stores/'+r.id+'/journal','POST',{...item,cost:item.cost||null,asset:item.asset||null});
     await updateLog(r,item.kind);return
    }
    if(f.dataset.form==='edit')await write('/stores/'+r.id,'PUT',{...Object.fromEntries(fd),revision:p.fields.revision});
    else await uploadApi(base+'/stores/'+r.id+'/files',fd);
    if(selected===r)await open(r)
   }
   flash('Сохранено')
  }catch(err){flash(err.message,'error')}finally{b.disabled=false}
 };
 el.innerHTML='<p class="small">Загружаем сводку…</p>';
 try{d=await get();main();
 const timer=setInterval(async()=>{
  if(!el.isConnected){clearInterval(timer);return}
  if(document.hidden||selected||el.querySelector('details[open]')||el.contains(document.activeElement))return;
  try{const next=await get();if(el.isConnected&&!selected&&!el.querySelector('details[open]')&&!el.contains(document.activeElement)){d=next;main()}}catch{}
 },300000)
 }catch(e){el.innerHTML=action(brief?'network':'reload','Сводка не загружена · повторить')}
}
function network(){
 const a=document.getElementById('app');a.innerHTML='<div class="ops" id="opNetwork"></div>';
 return load(a.firstElementChild)
}
return {home,network,inbox}
})();
