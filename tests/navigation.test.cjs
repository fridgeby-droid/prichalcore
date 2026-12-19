const {test}=require('node:test');
const assert=require('node:assert/strict');
const {JSDOM}=require('jsdom');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
function app(){const dom=new JSDOM('<div id="mainWrap"><div id="contextNav"></div><div id="flash"></div><main id="app"></main></div><nav id="nav"></nav>',{url:'https://core.test',runScripts:'outside-only',pretendToBeVisual:true});const w=dom.window,run=s=>vm.runInContext(s,dom.getInternalVMContext());const calls=[],requests=[];let handler=async p=>p.includes('/meta')?{}:p==='/api/dashboard/badges'?{}:[];
w.matchMedia=()=>({matches:false});w.confirm=()=>true;w.fetch=async(p,o)=>{calls.push(p);requests.push({path:p,options:o});return {ok:true,json:async()=>handler(p)}};
run(fs.readFileSync(path.join(__dirname,'../miniapp/screens.1.7.31.js'),'utf8'));w.scrollTo=()=>{};
for(const f of ['cache','app','directories','order-tools']){let source=fs.readFileSync(path.join(__dirname,`../miniapp/${f}.1.7.31.js`),'utf8');if(f==='app')source=source.slice(0,source.lastIndexOf('auth().catch'));run(source);}
run(fs.readFileSync(path.join(__dirname,'../miniapp/transfers.1.7.38.js'),'utf8'));
run(fs.readFileSync(path.join(__dirname,'../miniapp/ranking.1.7.42.js'),'utf8'));
run(fs.readFileSync(path.join(__dirname,'../miniapp/badges.1.7.43.js'),'utf8'));
run(fs.readFileSync(path.join(__dirname,'../miniapp/operations.1.7.46.js'),'utf8'));
run(fs.readFileSync(path.join(__dirname,'../miniapp/targets.1.7.41.js'),'utf8'));
run("state.token='test';state.user={role:'admin',full_name:'Test'};renderNav();");return {w,run,calls,requests,handler:f=>handler=f,close:()=>w.close()};}
const tick=()=>new Promise(r=>setImmediate(r));
test('warmed employees/tasks/knowledge navigate without foreground HTTP',async()=>{const a=app();try{for(const page of ['employees','tasks','knowledge']){await a.run(`go('${page}')`);await tick();const before=a.calls.length;await a.run(`go('${page}')`);await tick();assert.equal(a.calls.length,before,page);assert.equal(a.w.document.querySelector('.screen-skeleton'),null);assert.ok(!a.w.document.getElementById('app').textContent.includes('undefined'));}}finally{a.close();}});
test('task metadata and rows start in parallel',async()=>{const a=app();try{const release=[];a.handler(p=>p.startsWith('/api/tasks-v2')?new Promise(r=>release.push(()=>r(p.endsWith('/meta')?{}:[]))):{});const job=a.run("go('tasks')");await tick();assert.equal(release.length,2);release.forEach(r=>r());await job;}finally{a.close();}});
test('late previous section response cannot overwrite newer section',async()=>{const a=app();try{const release=[];a.handler(p=>p.startsWith('/api/employees')?new Promise(r=>release.push(()=>r(p.endsWith('/meta')?{}:[]))):p==='/api/dashboard/badges'?{}:[]);const old=a.run("go('employees')");await tick();await a.run("go('knowledge')");const expected=a.w.document.getElementById('app').innerHTML;release.forEach(r=>r());await old;assert.equal(a.w.document.getElementById('app').innerHTML,expected);assert.equal(a.run('state.page'),'knowledge');}finally{a.close();}});
test('stale cached screen opens while slow revalidation runs',async()=>{const a=app();try{await a.run("go('employees')");await tick();a.run('dataCache.now=()=>Date.now()+45000');let pending=0;a.handler(p=>p.startsWith('/api/employees')?new Promise(()=>pending++):{});let complete=false;a.run("go('employees')").then(()=>complete=true);await tick();assert.equal(complete,true);assert.equal(pending,2);assert.equal(a.w.document.querySelector('.screen-skeleton'),null);}finally{a.close();}});
test('preloading does not render another screen or change navigation',async()=>{const a=app();try{await a.run("go('knowledge')");const expected=a.w.document.getElementById('app').innerHTML;a.run("queueScreenWarmup('employees')");await new Promise(r=>setTimeout(r,260));assert.equal(a.w.document.getElementById('app').innerHTML,expected);assert.equal(a.run('state.page'),'knowledge');assert.ok(a.calls.includes('/api/employees/meta'));}finally{a.close();}});

test('directory screen keeps BIGINT IDs and requires explicit mapping selection',async()=>{const a=app();try{const id='90071992547409931234';const d={configured:true,status:'success',snapshot:{store_count:0,seller_count:1,stores:[],sellers:[{saby_seller_id:id,display_name:'<img src=x onerror=alert(1)>',observed_names:[],stores:[]}]},stores:[],employees:[{id:7,name:'Employee',active:true}],links:[]};a.handler(async p=>p==='/api/admin-center/saby'?d:{});await a.run("state.page='admin';state.adminTab='saby';sabyKind='seller';renderSabyDirectories()");assert.equal(a.w.document.querySelector('#sabyRows img'),null);assert.equal(a.w.document.getElementById('sabyTarget0').value,'');a.w.document.getElementById('sabyTarget0').value='7';await a.run('saveSabyLink(0)');const req=a.requests.find(r=>r.path.endsWith('/saby/link'));const payload=JSON.parse(req.options.body);assert.equal(payload.saby_id,id);assert.equal(payload.core_id,7);assert.equal(payload.expected_revision,0);}finally{a.close();}});

test('price admin preserves IDs, saves individual decimal step and escapes names',async()=>{const a=app();try{a.run(fs.readFileSync(path.join(__dirname,'../miniapp/prices.1.7.31.js'),'utf8'));a.run('function lazyMedia(){}');const catalog={id:1,name:'ДОСТАВКА',point_id:'23109',external_id:'66',supplier_id:3,status:'success'};a.handler(p=>p.endsWith('/1/items')?[{id:4,name:'<script>x</script>',unit:'кг',present:true,ready:false,step:null}]:{catalogs:[catalog],suppliers:[{id:3,name:'Supplier'}],configured:true});await a.run("state.page='admin';state.adminTab='prices';renderPriceLists()");await a.run('openPriceItems(1)');assert.equal(a.w.document.querySelector('#app script'),null);a.w.document.getElementById('priceStep4').value='0.5';await a.run("savePriceStep(0,document.createElement('button'))");const request=a.requests.find(r=>r.path.endsWith('/items/4/step'));assert.deepEqual(JSON.parse(request.options.body),{step:'0.5',unit:'кг'});assert.match(a.w.document.getElementById('priceReady4').textContent,/Доступен/);}finally{a.close();}});
test('quantity buttons retain exact fractional values and clamp to zero',()=>{const a=app();try{a.run(fs.readFileSync(path.join(__dirname,'../miniapp/prices.1.7.31.js'),'utf8'));a.w.document.getElementById('app').innerHTML='<div id="ordItems"><input data-product="1" step="0.1" value="0.2"></div>';a.run('changeOrderQuantity(1,1)');assert.equal(a.w.document.querySelector('input').value,'0.3');a.run('changeOrderQuantity(1,-1);changeOrderQuantity(1,-1);changeOrderQuantity(1,-1);changeOrderQuantity(1,-1)');assert.equal(a.w.document.querySelector('input').value,'0');}finally{a.close();}});

test('pending user gets explicit approval action with selected role',async()=>{const a=app();try{a.handler(p=>p==='/api/admin-center/users'?[{id:9,full_name:'Pending',telegram_id:999,status:'pending',active:true,role_key:'seller',role_name:'Seller'}]:p==='/api/admin-center/meta'?{roles:[{key:'seller',name:'Seller'},{key:'mentor',name:'Mentor'}]}:[]);await a.run("state.page='admin';state.adminTab='users';renderAdminUsers()");const button=[...a.w.document.querySelectorAll('button')].find(x=>x.textContent==='Одобрить доступ');assert.ok(button);a.w.document.getElementById('adminUserRole9').value='mentor';await a.run("approveAdminUser(9,document.createElement('button'))");const request=a.requests.find(r=>r.path.endsWith('/users/9/approve'));assert.deepEqual(JSON.parse(request.options.body),{role_key:'mentor'});}finally{a.close();}});

test('catalog view toggle retains entered quantities',()=>{const a=app();try{a.w.document.getElementById('app').innerHTML='<button id="orderViewToggle"></button><div id="ordProductGroups"><input data-product="1" value="1.5"></div>';a.run('toggleOrderCatalogView()');assert.ok(a.w.document.getElementById('ordProductGroups').classList.contains('catalog-tiles'));assert.equal(a.w.document.querySelector('input').value,'1.5');a.run('toggleOrderCatalogView()');assert.equal(a.w.document.querySelector('input').value,'1.5');}finally{a.close();}});
test('comment-only detail permits edit and overdue counter is marked',()=>{const a=app();try{a.run("state.currentOrder={id:1,status:'comment_only',comment:'Текст',items:[]};state.orderEditItems=[];state.orderAvailableProducts=[];renderOrderDetail()");assert.equal(a.w.document.getElementById('detailOrderComment').disabled,false);assert.ok(a.w.document.getElementById('detailAddProduct'));const html=a.run("progressStoreCard({store_name:'Магазин',done:0,total:1,overdue:true,suppliers:[{name:'Поставщик',done:false}]})");assert.match(html,/progress-count overdue/);assert.match(a.run("orderTime('2026-10-21T03:00:00+00:00')"),/08:00/);}finally{a.close();}});
test('employee store filter and read-only profile navigation',async()=>{const a=app();try{a.handler(p=>p==='/api/employees/meta'?{stores:[{id:1,name:'One'},{id:2,name:'Two'}]}:p==='/api/employees'?[{id:1,full_name:'First',store_ids:[1]},{id:2,full_name:'Second',store_ids:[2]}]:p.startsWith('/api/profile/me?')?{id:2,full_name:'Second',stores:[]}:{});await a.run("state.employeeStore='2';renderEmployees()");assert.equal(a.w.document.querySelectorAll('.employee-card').length,1);await a.run('openEmployeeProfile(2)');assert.ok(a.calls.includes('/api/profile/me?employee_id=2'));assert.equal([...a.w.document.querySelectorAll('.profile-tabs button')].some(x=>x.textContent==='Настройки'),false);}finally{a.close();}});
test('product editor sends exact decimal step and source reset',async()=>{const a=app();try{a.run("state.orderAdminData={products:[{id:1,name:'Manual',unit:'кг',supplier_id:2,imported:true,step_qty:'0.5',source_name:'Saby',source_unit:'шт'}],suppliers:[{id:2,name:'Supplier'}],categories:[]};renderOrderAdmin=async()=>{};");await a.run('oaEditProduct(1)');a.run("resetProductSource('unit')");a.w.document.getElementById('peStep').value='0.25';await a.run('saveProductEditor()');const req=a.requests.find(x=>x.path==='/api/order-settings/products/1');const body=JSON.parse(req.options.body);assert.equal(body.step_qty,'0.25');assert.equal(body.expected_unit,'шт');assert.deepEqual(body.reset_source,['unit']);assert.equal(a.w.document.getElementById('workSheet'),null);}finally{a.close();}});

test('badge navigation refresh is throttled but mutations refresh immediately once',async()=>{const a=app();try{let badge=3;a.handler(p=>p==='/api/dashboard/badges'?{orders:badge}:{});await a.run('refreshNavBadges()');const count=()=>a.calls.filter(p=>p==='/api/dashboard/badges').length;assert.equal(count(),1);a.run('state.lastBadgeRefresh=Date.now()-6000');await a.run('refreshNavBadges()');assert.equal(count(),1);badge=2;await a.run("(async()=>{await api('/api/orders/1',{method:'DELETE'});await refreshNavBadges(true)})()");await new Promise(r=>setTimeout(r,120));assert.equal(count(),2);assert.equal(a.run('state.navBadges.orders'),2);a.run('state.lastBadgeRefresh=Date.now()-31000');await a.run('refreshNavBadges()');assert.equal(count(),3);}finally{a.close();}});
test('inspection start screen fetches only lightweight context',async()=>{const a=app();try{a.handler(p=>p==='/api/inspections/conduct-context'?{meta:{stores:[{id:1,name:'Store'}]},forms:[{id:2,name:'Checklist',store_ids:[]}],drafts:[]}:{});await a.run("state.page='inspections';renderInspectionConduct()");assert.ok(a.w.document.getElementById('inspectionTemplate').textContent.includes('Checklist'));assert.equal(a.calls.filter(p=>p.startsWith('/api/inspections/')).length,1);}finally{a.close();}});

test('return restores exact DOM, listeners, input and scroll without waiting for server',async()=>{const a=app();try{await a.run("go('employees')");const root=a.w.document.getElementById('app');const input=a.w.document.createElement('input');input.value='Несохранённый поиск';let clicks=0;input.onclick=()=>clicks++;root.append(input);input.dispatchEvent(new a.w.Event('input',{bubbles:true}));a.w.scrollTo=(x,y)=>{a.lastScroll=[x,y]};Object.defineProperty(a.w,'scrollY',{value:321,configurable:true});await a.run("go('knowledge')");a.run('screenLoadedAt=0; for(const x of screenCache.entries.values())x.loadedAt=0');a.handler(()=>new Promise(()=>{}));await a.run("go('employees')");assert.equal(input.isConnected,true);assert.equal(input.value,'Несохранённый поиск');input.click();assert.equal(clicks,1);assert.equal(a.w.coreLastNavigation.restored,true);await new Promise(r=>setTimeout(r,30));assert.deepEqual(a.lastScroll,[0,321]);}finally{a.close();}});

test('account change cannot save or restore the old account screen',async()=>{const a=app();try{await a.run("go('employees')");const old=a.w.document.getElementById('app').firstChild;await a.run("go('knowledge')");a.run("state.token='another';");await a.run("go('employees')");assert.equal(old.isConnected,false);assert.equal(a.w.coreLastNavigation.restored,false);assert.equal(a.run('screenCache.entries.size'),0);}finally{a.close();}});

test('background update preserves a dirty screen and offers explicit refresh',async()=>{const a=app();try{await a.run("go('employees')");const el=a.w.document.createElement('input');el.value='draft';a.w.document.getElementById('app').append(el);el.dispatchEvent(new a.w.Event('input',{bubbles:true}));a.handler(p=>p==='/api/employees'?[{id:1,full_name:'Changed',stores:[]}]:{});await a.run('revalidateScreen(navigationEpoch,true)');assert.equal(el.isConnected,true);assert.equal(el.value,'draft');assert.match(a.w.document.getElementById('dataUpdateNotice').textContent,/сохранены/);}finally{a.close();}});

test('403 during background validation removes protected screen snapshots',async()=>{const a=app();try{await a.run("go('employees')");await a.run("go('knowledge')");a.w.fetch=async()=>({ok:false,status:403,json:async()=>({detail:'Forbidden'})});await a.run('revalidateScreen(navigationEpoch,true)');assert.equal(a.run('screenCache.entries.size'),0);assert.match(a.w.document.getElementById('app').textContent,/Доступ изменился/);}finally{a.close();}});

test('failed write keeps unsaved input marked dirty',async()=>{const a=app();try{await a.run("go('employees')");a.run('screenDirty=true');a.w.fetch=async()=>({ok:false,status:500,json:async()=>({detail:'error'})});await assert.rejects(a.run("api('/api/employees/1',{method:'PUT'})"));assert.equal(a.run('screenDirty'),true);}finally{a.close();}});

test('successful write invalidates clean saved screens',async()=>{const a=app();try{await a.run("go('employees')");await a.run("go('knowledge')");assert.equal(a.run('screenCache.entries.size'),1);await a.run("api('/api/employees/1',{method:'PUT'})");assert.equal(a.run('screenCache.entries.size'),0);}finally{a.close();}});

test('navigation after mutation renders current data instead of saving the old DOM',async()=>{const a=app();try{await a.run("go('employees')");const old=a.w.document.getElementById('app').firstChild;await a.run("api('/api/employees/1',{method:'PUT'});go('employees')");assert.equal(old.isConnected,false);assert.equal(a.w.coreLastNavigation.restored,false);}finally{a.close();}});
test('changed clean list refreshes from background response',async()=>{const a=app();try{await a.run("go('employees')");a.handler(p=>p==='/api/employees'?[{id:1,full_name:'Updated Employee',stores:[]}]:{});await a.run('revalidateScreen(navigationEpoch,true)');assert.match(a.w.document.getElementById('app').textContent,/Updated Employee/);}finally{a.close();}});
test('late revalidation cannot overwrite a different active screen',async()=>{const a=app();try{await a.run("go('employees')");const release=[];a.handler(p=>p.startsWith('/api/employees')?new Promise(r=>release.push(()=>r([]))):[]);const job=a.run('revalidateScreen(navigationEpoch,true)');await tick();await a.run("go('knowledge')");const html=a.w.document.getElementById('app').innerHTML;release.forEach(r=>r());await job;assert.equal(a.w.document.getElementById('app').innerHTML,html);}finally{a.close();}});

test('product filters combine without HTTP and retain create form input',()=>{const a=app();try{a.run(`state.orderAdminTab='products';state.orderAdminData={suppliers:[{id:1,name:'A'},{id:2,name:'B'}],categories:[{id:3,name:'Cat'}],units:[],products:[{id:1,name:'Мёд',supplier_id:1,category_id:3,active:true},{id:2,name:'Мед',supplier_id:2,active:false}]};document.getElementById('app').innerHTML=renderOrderAdminPanel();applyProductFilters();`);const d=a.w.document;d.getElementById('oaProdName').value='Draft';d.getElementById('pfQuery').value='мед';d.getElementById('pfSupplier').value='1';d.getElementById('pfActive').value='1';a.run('applyProductFilters(true)');assert.equal(d.querySelector('[data-filter-product="1"]').style.display,'');assert.equal(d.querySelector('[data-filter-product="2"]').style.display,'none');assert.equal(d.getElementById('oaProdName').value,'Draft');assert.equal(a.calls.length,0);a.run('resetProductFilters()');assert.match(d.getElementById('pfCount').textContent,/2 из 2/);}finally{a.close();}});
test('bulk schedule submits selected shops and days in one request',async()=>{const a=app();try{a.run(`state.orderScheduleData={stores:[{id:1,name:'A',active:true},{id:2,name:'B',active:true},{id:3,name:'Off',active:false}],suppliers:[{id:4,name:'Supplier',active:true}]};openBulkOrderSchedule();selectBulkStores(true);`);assert.equal(a.w.document.querySelectorAll('[data-bulk-store]:checked').length,2);a.w.document.getElementById('bulkSchSupplier').value='4';a.w.document.querySelector('[data-bulk-store="2"]').checked=false;a.w.document.querySelector('[data-bulk-day="1"]').checked=true;a.handler(()=>({store_count:1}));await a.run('saveBulkOrderSchedule(document.createElement("button"))');const req=a.requests.find(r=>r.path.endsWith('/schedule/bulk'));assert.deepEqual(JSON.parse(req.options.body),{supplier_id:4,store_ids:[1],weekdays:[1]});}finally{a.close();}});

test('price deletion requires confirmation and uses selected catalog',async()=>{const a=app();try{a.run(fs.readFileSync(path.join(__dirname,'../miniapp/prices.1.7.31.js'),'utf8'));a.run("priceView={catalogs:[{id:12,name:'Test'}]};renderPriceLists=async()=>{};");a.w.confirm=()=>false;await a.run('deletePrice(12,document.createElement("button"))');assert.equal(a.requests.length,0);a.w.confirm=()=>true;await a.run('deletePrice(12,document.createElement("button"))');assert.equal(a.requests[0].path,'/api/admin-center/price-lists/12');assert.equal(a.requests[0].options.method,'DELETE');}finally{a.close();}});

test('schedule selects only returned stores locally and handles empty assignments',async()=>{const a=app();try{a.handler(p=>p==='/api/order-settings/schedule'?{data_scope:'stores',stores:[{id:1,name:'One',active:true},{id:2,name:'Two',active:true}],suppliers:[],rules:[]}:{});await a.run('renderOrderSchedule()');assert.match(a.w.document.getElementById('scheduleStoreFilter').textContent,/Все мои магазины/);const count=a.calls.length;a.run("state.orderScheduleStore='2';drawOrderSchedule()");assert.equal(a.w.document.querySelectorAll('.store-cell').length,1);assert.equal(a.w.document.querySelector('.store-cell').textContent,'Two');assert.equal(a.calls.length,count);a.run('state.orderScheduleData.stores=[];drawOrderSchedule()');assert.match(a.w.document.getElementById('app').textContent,/Нет доступных магазинов/);}finally{a.close();}});

test('large order selection zone selects without opening card',async()=>{const a=app();try{a.handler(p=>p.startsWith('/api/orders?')?[{id:1,store_name:'Store',supplier_name:'Supplier',status:'new',created_at:'2026-10-26T05:00:00Z'}]:[]);await a.run('renderOrderList()');const zone=a.w.document.querySelector('.order-select-zone');assert.ok(zone);let opened=0;a.w.openOrder=()=>opened++;const input=zone.querySelector('input');zone.onclick=a.w.Function('event',zone.getAttribute('onclick'));input.onchange=a.w.Function('event',input.getAttribute('onchange'));const card=zone.closest('.order-card');card.onclick=a.w.Function('event',card.getAttribute('onclick'));input.click();assert.equal(opened,0);assert.equal(a.run('state.selectedOrders.has(1)'),true);assert.ok(input.closest('.order-card').classList.contains('is-selected'));input.click();assert.equal(a.run('state.selectedOrders.size'),0);}finally{a.close();}});
test('order file refresh does not erase unsaved comment or quantity',async()=>{const a=app();try{a.run("state.currentOrder={id:1,status:'new',comment:'',attachments:[]};state.orderEditItems=[];state.orderAvailableProducts=[];renderOrderDetail()");a.w.document.getElementById('detailOrderComment').value='Не сохранено';a.handler(()=>[{id:2,filename:'<test>.xlsx',size_bytes:100}]);await a.run('refreshOrderFiles(1)');assert.equal(a.w.document.getElementById('detailOrderComment').value,'Не сохранено');assert.match(a.w.document.getElementById('orderFiles').textContent,/<test>.xlsx/);assert.equal(a.w.document.querySelector('#orderFiles test'),null);}finally{a.close();}});

test('bulk products selects only filtered rows and clears selection on new filter',()=>{const a=app();try{a.run(`state.orderAdminTab='products';state.orderAdminData={suppliers:[{id:1,name:'A'},{id:2,name:'B'}],categories:[],units:[],products:[{id:1,name:'One',supplier_id:1,active:true},{id:2,name:'Two',supplier_id:2,active:true}]};document.getElementById('app').innerHTML=renderOrderAdminPanel();applyProductFilters();`);a.w.document.getElementById('pfSupplier').value='1';a.run('applyProductFilters(true);selectVisibleProducts()');assert.equal(a.run('state.selectedProducts.size'),1);assert.equal(a.run('state.selectedProducts.has(1)'),true);a.w.document.getElementById('pfSupplier').value='';a.run('applyProductFilters(true)');assert.equal(a.run('state.selectedProducts.size'),0);}finally{a.close();}});
test('bulk products sends only requested fields and preserves category clear',async()=>{const a=app();try{a.run(`state.selectedProducts=new Set([1,2]);state.orderAdminData={products:[{id:1,unit:'шт',imported:false},{id:2,unit:'шт',imported:false}],suppliers:[{id:3,name:'Supplier',active:true}],categories:[]};openBulkProductEditor();`);a.w.document.getElementById('bpCategory').value='none';a.w.document.getElementById('bpStep').value='0.5';a.handler(()=>({count:2}));await a.run('saveBulkProducts(document.createElement("button"))');const req=a.requests.find(x=>x.path.endsWith('/products/bulk'));assert.deepEqual(JSON.parse(req.options.body),{ids:[1,2],changes:{category_id:null,step_qty:'0.5'},expected_units:{1:'шт',2:'шт'}});}finally{a.close();}});

test('manual transfer previews before posting and stops on uncertain result',async()=>{
 const a=app();
 try {
  const d=a.w.document;
  a.w.HTMLDialogElement.prototype.showModal=function(){this.open=true};
  a.handler(p=>p.endsWith('/preview')?[1,2].map(id=>({day:'18.12.2026',store_name:'Test',receiver:id,orders:[{id,supplier:'РЦ'}],items:[{name:'Сыр',qty:'0.3',unit:'кг'}],fingerprint:'abc'})):{number:'CORE-0001',state:'unknown'});
  await a.run("state.selectedOrders=new Set([1,2]);previewTransfers(document.getElementById('app'))");
  assert.match(d.querySelector('dialog').textContent,/0,3 кг/);
  assert.ok(!a.calls.includes('/api/transfers/create'));
  await d.querySelector('dialog button').onclick();
  assert.equal(a.calls.filter(p=>p.endsWith('/create')).length,1);
  assert.match(d.querySelector('dialog').textContent,/Не отправлено/);
 }finally{a.close()}
});

test('admin metrics filter locally and escape names',async()=>{
 const a=app();
 try{
  a.run(fs.readFileSync(path.join(__dirname,'../miniapp/metrics.1.7.40.js'),'utf8'));
  const totals={revenue:'10',checks:1,returns:'0',average:'10',return_checks:0};
  a.handler(()=>({start:'2026-12-18',end:'2026-12-18',generated:'2026-12-18T10:00:00Z',hour:8,
    stores:[{point:'1',name:'<img>',totals,sellers:[{id:'3',kind:'shared',name:'Касса',totals}]}],sellers:[],totals}));
  await a.run("state.page='admin';setAdminTab('metrics')");
  const d=a.w.document;
  assert.equal(d.querySelector('#metricsBody img'),null);
  const select=d.getElementById('metricsShop');
  select.value='1';select.onchange({target:select});
  d.getElementById('metricsSellers').click();
  assert.match(d.getElementById('metricsBody').textContent,/Общая учётка/);
  assert.equal(a.calls.filter(p=>p.includes('/metrics')).length,1);
 }finally{a.close()}
});
test('personal report switches scope, chart and history',async()=>{
 const a=app();
 try{
  for(const name of ['metrics','performance'])a.run(fs.readFileSync(path.join(__dirname,'../miniapp/'+name+'.1.7.40.js'),'utf8'));
  const totals={revenue:'123.00',checks:1,average:'123.00',returns:'0',return_checks:0};
  a.handler(p=>p.includes('/personal')?{linked:true,today:'2026-01-02',shift:'DAY',generated:'2026-01-02T10:00:00Z',timezone:'Asia/Yekaterinburg',current:totals,month:totals,count:1,per_shift:'123',daily:[{day:'2026-01-01',totals}],history:[{day:'2026-01-01',started:'2026-01-01T04:00:00Z',ended:'2026-01-01T12:00:00Z',shift:'DAY',store:'<img>',events:1,revenue:'123'}]}:{stores:[],sellers:[],totals:null});
  const d=a.w.document;
  a.run("state.user={role:'seller',permissions:{'metrics.view':{access_level:'view',data_scope:'own'}}};document.getElementById('app').innerHTML=performancePanel();loadMySales()");
  await tick();
  assert.equal(d.getElementById('perfTeam'),null);
  assert.match(d.querySelector('.perfGraph button').title,/123/);
  assert.equal(d.querySelector('.perfRow img'),null);
  a.run("state.user.permissions['metrics.view'].data_scope='stores';document.getElementById('app').innerHTML=performancePanel();loadMySales()");
  d.getElementById('perfTeam').click();await tick();
  assert.ok(d.getElementById('metricsSellers'));
  assert.ok(a.calls.some(x=>x.startsWith('/api/performance/team')));
 }finally{a.close()}
});
test('rankings switch criteria and stores locally',async()=>{
 const a=app();try{
  const row={name:'Иванов <img>',mine:true,revenue:'15',average:'5',checks:3,places:{revenue:2,average:1,checks:1}};
  a.handler(()=>({start:'2026-12-01',end:'2026-12-10',stores:[{...row,mine:false,id:1,percent:'50',places:{...row.places,percent:1}}],plan_enabled:true,staff:{1:{rows:[],omitted:1}},all_staff:{rows:[row],omitted:0}}));
  await a.run('renderRanking()');
  const d=a.w.document;
  assert.equal(d.getElementById('rankSort').value,'revenue');
  assert.match(d.querySelector('.rankSummary').textContent,/№ 2/);
  assert.equal(d.querySelector('.rankRow img'),null);
  d.getElementById('rankSort').onchange({target:{value:'average'}});
  assert.match(d.querySelector('.rankSummary').textContent,/№ 1/);
  d.getElementById('rankShop').onchange({target:{value:'1'}});
  assert.equal(d.querySelector('.rankRow'),null);
  d.getElementById('ratingStores').click();
  assert.equal(d.getElementById('rankSort').value,'percent');
  assert.equal(a.calls.filter(p=>p.startsWith('/api/ratings/sales')).length,1)
 }finally{a.close()}
});

test('achievement editor, collection and private progress',async()=>{
 const a=app();try{
  a.handler(p=>p.endsWith('/admin')?{enabled:true,rules:{manual:'Вручную'},rarities:['Редкая'],badges:[]}:
   {enabled:true,level:{name:'Юнга',number:1,start:0,next:100},xp:25,history:[],pending:[{secret:true}]});
  await a.run("renderAdminCenterTab('badges')");
  const d=a.w.document;
  d.querySelector('[data-act="edit0"]').click();
  assert.equal(d.querySelector('[name="rule"]').value,'manual');
  d.getElementById('app').innerHTML='<div id="badgePanel"></div>';
  await a.run("badgeUI.profile(null)");
  assert.match(d.getElementById('badgePanel').textContent,/Секретное достижение/);
  assert.equal(d.querySelector('progress').value,25);
 }finally{a.close()}
});

test('isolated game for all active roles, no profile or token passed to frame',async()=>{
 const a=app();try{
  for(const role of ['seller','mentor','manager','operations_director','leader','admin','custom']){
    a.run("state.user={role:'"+role+"',permissions:{}};renderNav()");
    assert.equal(a.w.document.querySelectorAll('#nav [data-page="game"]').length,1);
    await a.run("go('game')");
    const frame=a.w.document.querySelector('#app iframe');
    assert.equal(frame.getAttribute('sandbox'),'allow-scripts');
    assert.equal(frame.getAttribute('src'),'/static/game/index.html?v=1744');
    assert.equal(frame.referrerPolicy,'no-referrer');
    await a.run("go('employees',{refresh:true})");
    assert.equal(a.w.document.querySelector('#app iframe'),null);
  }
  a.run("state.token='';state.user=null;renderGame()");
  assert.equal(a.w.document.querySelector('#app iframe'),null);
 }finally{a.close()}
});
test('network filters stores and escapes names',async()=>{
 const a=app();try{
  a.handler(()=>({day:'2026-12-19',stores:[{id:1,name:'Камская <img>',tasks:1},{id:2,name:'Парковый'}]}));
  await a.run("go('network')");
  const d=a.w.document;
  assert.equal(d.querySelectorAll('.opShop').length,2);
  assert.equal(d.querySelector('.opShop img'),null);
  d.querySelector('[data-filter]').click();
  assert.equal(d.querySelectorAll('.opShop').length,1);
  assert.match(d.querySelector('.opShop').textContent,/Камская/);
 }finally{a.close()}
});
