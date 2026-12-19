function canViewTeam(){
  return isAdmin() || (permission('metrics.view') &&
    ['stores','network'].includes(state.user?.permissions?.['metrics.view']?.data_scope));
}

function performancePanel(){
  if(!permission('metrics.view') || (state.viewedEmployee&&!canViewTeam()))return '';
  return `<section class="perf">
    <div class="profile-section-head"><h3>${state.viewedEmployee?'Показатели сотрудника':'Мои показатели'}</h3></div>
    ${!state.viewedEmployee&&canViewTeam()?'<div class="order-tabs" style="position:static"><button class="active" id="perfMine">Мои</button><button id="perfTeam">Магазины и команда</button></div>':''}
    <div id="mySales"></div></section>`;
}

function loadMySales(){
  const out=document.getElementById('mySales'), mine=document.getElementById('perfMine'), team=document.getElementById('perfTeam');
  function select(group){
    mine?.classList.toggle('active',!group);
    team?.classList.toggle('active',group);
    const panel=document.createElement('div');
    out.replaceChildren(panel);
    if(group)renderMetrics('today',false,'stores','',panel);
    else showPerformance(panel,state.viewedEmployee);
  }
  if(team){team.onclick=()=>select(true);mine.onclick=()=>select(false)}
  select(false);
}

async function showPerformance(panel,employee,refresh=false,point=""){
  const params=new URLSearchParams();
  if(point)params.set('point',point);
  if(employee)params.set('employee_id',employee);
  if(refresh)params.set('refresh','true');
  panel.innerHTML='<div class="small">Загружаем показатели…</div>';
  const again=()=>showPerformance(panel,employee,true,point);
  try{
    const d=await api('/api/performance/personal?'+params,{cache:'no-store'});
    if(!panel.isConnected)return;
    panel.innerHTML=d.linked?performanceBody(d):'<div class="notice">Нет личной привязки к кассовой учётке Saby. Администратор может настроить её в разделе «Связь с Saby».</div>';
  }catch(e){
    if(!panel.isConnected)return;
    panel.innerHTML=`<div class="notice error">${esc(e.message||'Не удалось загрузить показатели')}</div>`;
  }
  const b=document.createElement('button');
  b.className='btn secondary mini';b.textContent='Обновить показатели';b.onclick=again;
  panel.append(b);
}

function performanceBody(d){
  const money=n=>n==null?'—':Number(n).toLocaleString('ru-RU',{maximumFractionDigits:2})+' ₽';
  const type=s=>s==='DAY'?'День':'Ночь';
  const time=t=>new Date(t).toLocaleTimeString('ru-RU',{timeZone:d.timezone,hour:'2-digit',minute:'2-digit'});
  const cell=(label,v)=>`<div><div class="small">${esc(label)}</div><b>${esc(v)}</b></div>`;
  const stats=t=>t?`<div class="perfGrid">${cell('Выручка',money(t.revenue))}${cell('Чеки продаж',t.checks)}${cell('Средний чек',money(t.average))}${cell('Возвраты · '+t.return_checks,money(t.returns))}</div>`:'<div class="small">Нет данных о платежах</div>';
  const max=Math.max(1,...d.daily.map(x=>Number(x.totals?.revenue||0)));
  const graph=d.daily.map((x,i)=>{
    const label=fmtDateOnly(x.day)+' · '+(x.totals?money(x.totals.revenue):'нет данных');
    return `<button type="button" aria-label="${esc(label)}" title="${esc(label)}" onclick="this.parentNode.nextElementSibling.textContent=this.title"><i style="height:${x.totals?Math.max(3,Number(x.totals.revenue)/max*100):0}%"></i><span>${i+1}</span></button>`;
  }).join('');
  const history=d.history.map(w=>`<div class="perfRow"><div><b>${fmtDateOnly(w.day)} · ${type(w.shift)}</b><div>${esc(w.store)}</div><div class="small">${time(w.started)} – ${time(w.ended)} · операций: ${w.events}</div></div><div><b>${money(w.revenue)}</b>${w.review?'<div class="small">На проверке</div>':''}${w.active?'<div class="small">Текущий период</div>':''}</div></div>`).join('');
  return `<div class="card">
    <div class="small">Текущая смена · ${type(d.shift)} · ${fmtDateOnly(d.today)}</div>
    ${stats(d.current)}
    <h3>С начала месяца</h3>${stats(d.month)}
    <div class="perfGrid">${cell('Отработано смен',d.count)}${cell('В среднем за смену',money(d.per_shift))}</div>
    <div class="small">По сменам AI, без текущего периода и смен на проверке. Возвраты не вычитаются из выручки.</div>
    <h3>Выручка по дням</h3>
    <div class="perfGraph">${graph}</div><div class="small">Выберите день для просмотра суммы</div>
    <div class="perfDelta">${d.change==null?'Недостаточно данных для сравнения':`<strong>${Number(d.change)>0?'+':''}${esc(d.change)}%</strong> к прошлому месяцу · первые ${d.days} дн.<div class="small">${money(d.comparable.revenue)} против ${money(d.previous.revenue)}</div>`}</div>
    <details><summary>История смен за два месяца (${d.history.length})</summary>${history||'<p>Смен пока нет</p>'}</details>
    <p class="small">Отчёт AI: ${fmtDateTime(d.generated)}. Данные могут быть неполными. Границы смен по кассе могут отличаться от времени платежей.</p>
  </div>`;
}
