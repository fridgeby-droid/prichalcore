const transferStates={
  sending:'Отправка · проверьте позже',draft:'Черновик',posted:'Проведено в Saby',
  review:'Проверьте документ в Saby',collision:'Номер уже занят · нужна сверка',
  unknown:'Результат неизвестен · проверьте номер',preflight_failed:'Не отправлено · проверьте настройки AI, склады и доступ к №503'
};
function transferSwitch(s){
  if(!permission('orders.transfer','edit')||!permission('orders.suppliers_edit','edit'))return '';
  return `<label class="order-select-all"><input type="checkbox" ${s.saby_transfer?'checked':''} onchange="toggleTransfer(this,${s.id})">Создавать перемещение в Saby</label>`;
}
async function toggleTransfer(el,id){
  el.disabled=true;
  try{
    await api('/api/order-settings/suppliers/'+id,{method:'PATCH',body:JSON.stringify({saby_transfer:el.checked})});
    state.orderAdminData.suppliers.find(x=>x.id===id).saby_transfer=el.checked;
    flash('Настройки поставщика сохранены');
  }catch(e){el.checked=!el.checked;flash(e.message,'error')}finally{el.disabled=false}
}
function transferLabel(o,detail=false){
  if(!o.transfer)return '';
  const t=o.transfer;
  const check=detail&&permission('orders.bulk','edit')&&permission('orders.transfer','edit');
  return `<div class="small">Saby · ${esc(t.number)} · ${esc(transferStates[t.state]||'Проверить')}</div>`+
    (check?`<button class="btn secondary" onclick="checkTransfer(this,${o.id})">Проверить в Saby</button>`:'');
}
async function checkTransfer(el,id){
  el.disabled=true;
  try{
    await api('/api/transfers/check/'+id,{method:'POST'});
    if(el.isConnected)await openOrder(id);
  }catch(e){flash(e.message,'error')}finally{el.disabled=false}
}
async function previewTransfers(el){
  const ids=[...(state.selectedOrders||[])];
  if(!ids.length||ids.length>100)return flash('Выберите от 1 до 100 принятых заявок РЦ','error');
  el.disabled=true;
  try{
    const groups=await api('/api/transfers/preview',{method:'POST',body:JSON.stringify({ids})});
    if(!el.isConnected)return;
    const modal=document.createElement('dialog');
    modal.style.cssText='width:min(94vw,560px);max-height:85dvh;border:none;border-radius:20px;background:var(--bg,#fff);color:var(--text,#182522);padding:16px;overflow:auto';
    modal.innerHTML=`<h3>Перемещения · ${esc(groups[0].day)}</h3>
      <p class="small">Со склада РЦ · 3я водопроводная 5с1. Только товары из выбранных заявок. Цены заполнит Saby. Без проведения.</p>
      ${groups.map(g=>`<section class="card"><b>→ ${esc(g.store_name)} · склад ${g.receiver}</b>
      <p class="small">${g.orders.map(o=>'№'+o.id+' '+esc(o.supplier)).join(' · ')}</p>
      ${g.items.map(x=>`<div style="display:flex;justify-content:space-between;gap:12px;padding:5px 0"><span>${esc(x.name)}</span><b style="white-space:nowrap">${esc(x.qty.replace('.',','))} ${esc(x.unit)}</b></div>`).join('')}
      <p role="status"></p></section>`).join('')}
      <div style="position:sticky;bottom:0;background:inherit;padding:8px 0"><button class="btn">Создать черновики: ${groups.length}</button>
      <button class="btn secondary">Назад</button></div>`;
    document.body.append(modal);
    const [create,close]=modal.querySelectorAll('button');
    let busy=false,started=false;
    modal.oncancel=e=>{if(busy)e.preventDefault()};
    modal.onclose=()=>{modal.remove();if(started&&el.isConnected)renderOrderList().catch(e=>flash(e.message,'error'))};
    close.onclick=()=>modal.close();
    create.onclick=async()=>{
      if(started)return;
      started=busy=true;
      create.disabled=close.disabled=true;
      const notices=modal.querySelectorAll('[role=status]');
      for(const [i,g] of groups.entries()){
        create.textContent='Создание '+(i+1)+' из '+groups.length;
        notices[i].textContent='Отправка…';
        try{
          const r=await api('/api/transfers/create',{method:'POST',body:JSON.stringify({ids:g.orders.map(x=>x.id),fingerprint:g.fingerprint})});
          notices[i].textContent=r.number+' · '+transferStates[r.state];
          if(r.state!=='draft')break;
        }catch(e){notices[i].textContent=e.status&&e.status<500?e.message:'Проверьте статус в заявке перед повтором';break}
      }
      notices.forEach(n=>{if(!n.textContent)n.textContent='Не отправлено'});
      busy=false;create.hidden=true;close.disabled=false;close.textContent='Вернуться к заявкам';
    };
    modal.showModal();
  }catch(e){flash(e.message,'error')}finally{el.disabled=false}
}
