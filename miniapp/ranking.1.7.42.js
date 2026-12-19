async function renderRanking(period='month',tab='staff',metric='revenue',shop='',refresh=false){
  const root=document.createElement('section');
  root.className='ratingSales';
  document.getElementById('app').replaceChildren(root);
  const periods={today:'Сегодня',yesterday:'Вчера',week:'7 дней',month:'С начала месяца',previous_month:'Прошлый месяц'};
  const labels={revenue:'Выручка',average:'Средний чек',checks:'Чеки продаж',percent:'Выполнение плана'};
  const find=q=>root.querySelector(q);
  root.innerHTML=`<div class="row between"><h2>Рейтинг продаж</h2><button class="btn secondary mini" id="ratingUpdate">Обновить</button></div>
    <select id="ratingPeriod" aria-label="Период">${Object.entries(periods).map(([k,v])=>`<option value="${k}" ${period===k?'selected':''}>${v}</option>`).join('')}</select>
    <div class="order-tabs" style="position:static;margin:12px 0"><button id="ratingPeople">Продавцы</button><button id="ratingStores">Магазины</button></div>
    <div id="ratingResult" aria-live="polite">Загружаем результаты…</div>
    ${isAdmin()?'<button class="btn secondary" id="oldScore">Общий балл магазинов за неделю</button>':''}`;
  find('#ratingPeriod').onchange=e=>renderRanking(e.target.value,tab,metric,shop);
  find('#ratingUpdate').onclick=()=>renderRanking(period,tab,metric,shop,true);
  if(find('#oldScore'))find('#oldScore').onclick=async()=>{
    try{await renderRatings();const b=document.createElement('button');b.className='btn secondary';b.textContent='← Рейтинг продаж';b.onclick=()=>renderRanking(period,tab,metric,shop);document.getElementById('app').prepend(b)}
    catch(e){if(e.name!=='AbortError')flash(e.message,'error')}
  };
  const body=find('#ratingResult');
  let data;
  try{data=await api('/api/ratings/sales?period='+period+(refresh?'&refresh=true':''),{cache:'no-store'})}
  catch(e){body.textContent=e.message||'Рейтинг временно недоступен';return}
  if(!root.isConnected)return;
  if(!data.stores.length){body.textContent='Нет доступных магазинов';return}
  if(!data.staff[shop])shop='';
  const num=n=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:2});
  const display=(n,k)=>n==null?'—':num(n)+(k==='percent'?'%':k==='checks'?'':' ₽');
  const defaults=()=>data.plan_enabled&&data.stores.some(x=>x.percent!=null)?'percent':'revenue';
  function paint(){
    const staff=tab==='staff';
    find('#ratingPeople').classList.toggle('active',staff);
    find('#ratingStores').classList.toggle('active',!staff);
    const cols=Object.keys(labels).filter(k=>k!=='percent'||(!staff&&data.plan_enabled));
    if(!cols.includes(metric))metric='revenue';
    const group=shop?data.staff[shop]:data.all_staff;
    const rows=[...(staff?group.rows:data.stores)].sort((a,b)=>
      (a.places[metric]??Infinity)-(b.places[metric]??Infinity)||a.name.localeCompare(b.name,'ru'));
    const me=rows.find(x=>x.mine);
    const row=x=>{
      const place=x.places[metric];
      const other=cols.filter(k=>k!==metric).map(k=>labels[k]+': '+display(x[k],k)).join(' · ');
      return `<div class="card rankRow ${x.mine?'rankMine':''}">
       <span class="rankNo ${place<=3&&place?'rankTop':''}">${place??'—'}</span>
       <div><div class="rankLine"><b>${esc(x.name)}${x.mine?' · Вы':''}</b><strong>${display(x[metric],metric)}</strong></div>
       <div class="small">${other}</div>
       ${!place?`<div class="small">${x.linked===false?'Нет связи с Saby':metric==='percent'&&x.revenue!=null?'План не задан':'Нет данных'}</div>`:''}</div></div>`;
    };
    body.innerHTML=`<div class="rankFilters">
      ${staff?`<select id="rankShop" aria-label="Магазин"><option value="">Все доступные магазины</option>${data.stores.map(x=>`<option value="${x.id}" ${String(x.id)===shop?'selected':''}>${esc(x.name)}</option>`).join('')}</select>`:''}
      <select aria-label="Сортировка" id="rankSort">${cols.map(k=>`<option value="${k}" ${metric===k?'selected':''}>${labels[k]}</option>`).join('')}</select></div>
      <p class="small">${fmtDateOnly(data.start)} — ${fmtDateOnly(data.end)} · ${labels[metric]}</p>
      ${me?`<div class="rankSummary">Ваше место: <b>№ ${me.places[metric]}</b> · ${display(me[metric],metric)}</div>`:''}
      ${rows.map(row).join('')||'<div class="notice">Нет продаж по личным учёткам за этот период.</div>'}
      ${staff&&group.omitted?`<p class="small">Вне личного рейтинга: ${num(group.omitted)} чеков общих или непривязанных учёток.</p>`:''}
      <p class="small">Выручка до вычета возвратов. При равных результатах место общее. ${data.fallback?'Расчётных записей: '+num(data.fallback)+'. ':''}Последняя загрузка AI за часть или весь период: ${data.last_sync?fmtDateTime(data.last_sync):'не подтверждена'}. Данные могут быть неполными.</p>`;
    find('#rankSort').onchange=e=>{metric=e.target.value;paint()};
    if(staff)find('#rankShop').onchange=e=>{shop=e.target.value;paint()};
  }
  find('#ratingPeople').onclick=()=>{tab='staff';metric='revenue';paint()};
  find('#ratingStores').onclick=()=>{tab='stores';metric=defaults();paint()};
  paint();
}
