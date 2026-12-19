async function renderTargets(month='',refresh=false){
  const app=document.getElementById('app');
  const root=document.createElement('section');
  root.className='targets';
  root.innerHTML='<h2>План-факт</h2><div class="card">Загружаем планы магазинов…</div>';
  app.replaceChildren(root);
  const params=new URLSearchParams();
  if(month)params.set('month',month);
  if(refresh)params.set('refresh','true');
  let d;
  try{
    d=await api('/api/targets?'+params,{cache:'no-store'});
  }catch(e){
    if(root.isConnected)root.innerHTML=`<div class="notice error">${esc(e.message)}</div>`;
    return;
  }
  if(!root.isConnected)return;
  const money=n=>n==null?'—':Number(n).toLocaleString('ru-RU',{maximumFractionDigits:2})+' ₽';
  const period=d.month.slice(0,7), future=d.month>d.today, closed=d.days===0;
  const canEdit=d.rows.some(x=>x.editable);
  const total=d.total;
  const item=(text,value)=>`<div><div class="small">${esc(text)}</div><b>${esc(value)}</b></div>`;
  function bar(x){
    if(x.percent==null)return '';
    const p=Number(x.percent);
    return `<div class="targetProgress ${x.met?'met':''}"><div><i style="width:${Math.min(100,p)}%"></i></div><b>${p.toLocaleString('ru-RU')}%</b></div>`;
  }
  function card(x){
    return `<article class="card">
      <div class="row between"><b>${esc(x.name)}</b>${x.met?'<span class="pill good">Выполнен</span>':''}</div>
      ${bar(x)}
      <div class="targetGrid">${item('План',x.plan?money(x.plan):'Не задан')}${item('Факт',money(x.fact))}
      ${x.remaining==null?'':item(closed?'Не хватило':'Осталось',money(x.remaining))+(closed?'':item('Ориентир в день',money(x.daily)))}</div>
      ${x.reason?`<div class="small">${esc(x.reason)}</div>`:''}
      ${x.fallback?`<div class="small">Расчётных записей вместо платежей: ${x.fallback}</div>`:''}
    </article>`;
  }
  root.innerHTML=`<div class="row between"><h2>План-факт</h2><button class="btn mini secondary" id="targetReload">Обновить</button></div>
    <div class="targetMonth"><button aria-label="Предыдущий месяц" class="btn secondary">‹</button>
    <input type="month" aria-label="Месяц" min="2020-01" max="2100-12" value="${period}">
    <button aria-label="Следующий месяц" class="btn secondary">›</button></div>
    ${!d.available&&d.rows.length?'<div class="notice error">Не удалось загрузить факт из AI. Планы доступны.</div>':''}
    ${d.rows.length>1?`<div class="card"><b>Доступные магазины · ${d.rows.length}</b>
      ${bar(total)}<div class="targetGrid">${item(`План · ${d.planned} из ${d.rows.length}`,d.planned?money(d.plan_sum):'—')}
      ${item(`Факт · ${d.reported} из ${d.rows.length}`,d.reported?money(d.fact_sum):'—')}</div>
      ${total.percent==null?'<div class="small">Общий процент появится, когда по всем точкам будут план и факт.</div>':''}</div>`:''}
    ${canEdit?'<button class="btn" id="targetEdit">Задать планы на месяц</button>':''}
    <div id="targetForm"></div>
    <p class="small">${future?'Планирование будущего месяца.':closed?'Месяц завершён.':`Ориентир на день = остаток плана / ${d.days} дн., включая сегодняшний торговый день.`}
    Выручка до вычета возвратов. ${d.last_sync?'Последняя загрузка AI за часть или весь период: '+fmtDateTime(d.last_sync)+'.':'Загрузка за период не подтверждена.'}</p>
    <div class="targetList">${d.rows.map(card).join('')||'<div class="notice">Нет доступных магазинов. Проверьте закрепление точек.</div>'}</div>
    ${isAdmin()?'<button class="btn secondary" id="targetArchive">Архив ручного ввода</button>':''}`;
  const find=s=>root.querySelector(s), form=find('#targetForm');
  const change=(value,force=false)=>{
    if(!form.childNodes.length||confirm('Закрыть редактирование без сохранения?'))renderTargets(value,force);
    else find('input[type=month]').value=period;
  };
  find('#targetReload').onclick=()=>change(d.month,true);
  find('input[type=month]').onchange=e=>{
    if(e.target.value&&e.target.checkValidity())change(e.target.value+'-01');
    else e.target.value=period;
  };
  root.querySelectorAll('.targetMonth button').forEach((b,i)=>b.onclick=()=>{
    const date=new Date(d.month+'T00:00:00Z');
    date.setUTCMonth(date.getUTCMonth()+(i?1:-1));
    if(date.getUTCFullYear()>=2020&&date.getUTCFullYear()<=2100)change(date.toISOString().slice(0,10));
  });
  if(find('#targetArchive'))find('#targetArchive').onclick=()=>{if(!form.childNodes.length||confirm('Закрыть редактирование?'))renderPlans()};
  if(!canEdit)return;
  find('#targetEdit').onclick=()=>{
    const rows=d.rows.filter(x=>x.editable);
    find('#targetEdit').hidden=true;
    form.innerHTML=`<div class="card"><h3>Планы · ${period.slice(5)}.${period.slice(0,4)}</h3>
      <p class="small">Сумма в рублях. Чтобы снять план, очистите поле.</p>
      ${rows.map(x=>`<label class="targetLine"><span>${esc(x.name)}</span><input inputmode="decimal" placeholder="Не задан" value="${esc(x.plan||'')}"></label>`).join('')}
      <p id="targetError" role="alert"></p>
      <div class="row"><button id="targetSave" class="btn">Сохранить</button><button id="targetCancel" class="btn secondary">Отмена</button></div></div>`;
    find('#targetCancel').onclick=()=>{form.replaceChildren();find('#targetEdit').hidden=false};
    find('#targetSave').onclick=async()=>{
      const changes=[];
      const inputs=[...form.querySelectorAll('input')];
      const error=find('#targetError');
      for(const [i,x] of rows.entries()){
        const amount=inputs[i].value.replace(/\s/g,'').replace(',','.')||null;
        if(amount!==null&&(!/^\d{1,12}(?:\.\d{1,2})?$/.test(amount)||Number(amount)<=0)){
          error.textContent='Укажите положительную сумму с точностью до копейки: '+x.name;
          inputs[i].focus();return;
        }
        if(amount!==x.plan)changes.push({store_id:x.id,revision:x.revision,amount});
      }
      if(!changes.length){find('#targetCancel').click();return}
      const count=changes.filter(x=>x.amount===null).length;
      if(count&&!confirm('Снять планы магазинов: '+count+'?'))return;
      root.querySelectorAll('button,input').forEach(x=>x.disabled=true);
      try{
        await api('/api/targets',{method:'PUT',body:JSON.stringify({month:d.month,changes})});
        if(root.isConnected){flash('Планы сохранены');await renderTargets(d.month)}
      }catch(e){
        error.textContent=e.message;
        root.querySelectorAll('button,input').forEach(x=>x.disabled=false);
      }
    };
  };
}
