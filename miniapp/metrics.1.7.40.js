// Keep the report in this tab's handlers only, never in persistent storage.
async function renderMetrics(period='today', refresh=false, mode='stores', point='',host=null){
  if(host?!canViewTeam():!isAdmin()) return;
  const periods={today:'Сегодня',yesterday:'Вчера',week:'7 дней',month:'С начала месяца',previous_month:'Прошлый месяц'};
  const markup=`<div class="card">
    <div class="row between"><h3>Продажи · Причал AI</h3><button class="btn mini" id="metricsRefresh" disabled>Обновить</button></div>
    <select aria-label="Период" id="metricsPeriod">${Object.entries(periods).map(([k,v])=>`<option value="${k}" ${k===period?'selected':''}>${v}</option>`).join('')}</select>
    <div id="metricsInfo" class="small" style="margin-top:8px">Загружаем показатели…</div>
  </div><div id="metricsBody"></div>`;
  if(host)host.innerHTML=markup;else adminFrame("metrics",markup);
  const el=id=>document.getElementById('metrics'+id);
  const info=el('Info'), body=el('Body'), button=el('Refresh');
  el('Period').onchange=e=>renderMetrics(e.target.value,false,mode,point,host);
  button.onclick=()=>renderMetrics(period,true,mode,point,host);
  let data;
  try{
    data=await api((host?'/api/performance/team':'/api/admin-center/metrics')+'?period='+period+(refresh?'&refresh=true':''),{cache:'no-store'});
  }catch(e){
    if(info.isConnected){info.textContent=e.message||'Отчёт недоступен';button.disabled=false;}
    return;
  }
  if(!body.isConnected || (!host && (state.page!=='admin' || state.adminTab!=='metrics' || !isAdmin())))return;
  button.disabled=false;
  info.textContent=`${fmtDateOnly(data.start)}${data.start===data.end?'':' — '+fmtDateOnly(data.end)} · начало дня в ${data.hour}:00 (${data.timezone}). Отчёт: ${fmtDateTime(data.generated)}. Последняя успешная загрузка, затрагивающая период: ${data.last_sync?fmtDateTime(data.last_sync):'не подтверждена'}.`;
  const money=x=>x==null?'—':Number(x).toLocaleString('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2})+' ₽';
  const card=(name,t,note='')=>`<div class="card" style="overflow-wrap:anywhere"><b>${esc(name)}</b>
    <div class="small">${esc(note)}</div>
    ${t?`<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:10px">
      ${[['Выручка',money(t.revenue)],['Чеки',t.checks],['Средний чек',money(t.average)],['Возвраты · '+t.return_checks,money(t.returns)]].map(([label,value])=>`<div><div class="small">${label}</div><strong>${esc(String(value))}</strong></div>`).join('')}
    </div>${t.fallback?`<div class="small">Расчётных записей вместо платежей: ${t.fallback}</div>`:''}`:'<div class="notice">Нет данных</div>'}</div>`;
  const bySales=(a,b)=>Number(b.totals?.revenue??-1)-Number(a.totals?.revenue??-1);
  function draw(){
    const store=data.stores.find(s=>s.point===point);
    if(!store)point='';
    const source=store||data;
    const sellers=mode==='sellers';
    const rows=sellers?source.sellers:store?[store]:data.stores;
    body.innerHTML=`<div class="order-tabs" style="position:static"><button id="metricsStores" class="${sellers?'':'active'}">Магазины</button><button id="metricsSellers" class="${sellers?'active':''}">Продавцы</button></div>
      <select aria-label="Магазин" id="metricsShop" style="margin-bottom:10px"><option value="">Все магазины</option>${data.stores.map(s=>`<option value="${esc(s.point)}" ${s.point===point?'selected':''}>${esc(s.name)}</option>`).join('')}</select>
      ${store&&!sellers?'':card(store?store.name:(host?'Все доступные магазины':'Вся сеть'),source.totals,store?'':`С данными: ${data.stores.filter(s=>s.totals).length} из ${data.stores.length} магазинов`)}
      <div class="small" style="margin:0 0 12px">Выручка до вычета возвратов. Чеки — платежи продаж по данным AI. РЦ исключён. Данные могут быть неполными.</div>
      ${[...rows].sort(bySales).map(r=>card(r.name,r.totals,sellers?
        (r.kind==='employee'?'Сотрудник Core №'+r.id:(r.kind==='shared'?'Общая учётка':'Нет привязки к сотруднику')+' · '+(r.id?'Saby №'+r.id:'Без ID продавца')):
        (r.linked?'':'Нет привязки к магазину · ')+'Saby №'+r.point)+(host&&r.kind==='employee'?`<details class="perfDetail"><summary>Показатели за месяц · ${esc(r.name)}</summary><div data-person="${esc(r.id)}"></div></details>`:'')).join('')}`;
    body.querySelectorAll('.perfDetail').forEach(box=>box.ontoggle=()=>{
      const out=box.querySelector('[data-person]');
      if(box.open&&!out.childNodes.length)showPerformance(out,out.dataset.person,false,point);
    });
    el('Shop').onchange=e=>{point=e.target.value;draw()};
    el('Stores').onclick=()=>{mode='stores';draw()};
    el('Sellers').onclick=()=>{mode='sellers';draw()};
  }
  draw();
}
