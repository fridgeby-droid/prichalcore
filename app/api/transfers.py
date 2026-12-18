"""Preview selected accepted orders, then explicitly submit one store at a time."""
from collections import defaultdict
from datetime import datetime
import hashlib,json,os
from zoneinfo import ZoneInfo
import httpx
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import select
from app.core.security import get_current_user
from app.core.permissions import assert_own_or_scope,require_access
from app.db.database import get_db
from app.db.models import Order,OrderItem,Transfer,Supplier,Product,Store,ImportedPriceItem,ImportedPriceList
from app.services.price_import import settings,ImportErrorSafe
from app.transfer_routes import MAP,key

router=APIRouter(prefix='/api/transfers')
class Selection(BaseModel):
    ids:list[int]=Field(min_length=1,max_length=100)
class Confirm(Selection):
    fingerprint:str

def ensure(ok,message):
    if not ok:raise HTTPException(409,message)

def config():
    try:base,price_key,source=settings()
    except ImportErrorSafe as e:raise HTTPException(503,str(e))
    secret=os.getenv('CORE_TRANSFERS_API_KEY','').strip()
    if len(secret)<32 or secret in (price_key,os.getenv('CORE_DIRECTORY_API_KEY')):
        raise HTTPException(503,'Настройте отдельный ключ CORE_TRANSFERS_API_KEY')
    return base,secret,source

def authorize(db,user,o):
    for k in ('orders.list','orders.bulk','orders.transfer'):
        assert_own_or_scope(db,user,k,owner_user_id=o.created_by,store_id=o.store_id,
                            minimum='view' if k=='orders.list' else 'edit')

def plans(db,user,ids,lock=False):
    require_access(db,user,'orders.transfer','edit')
    base,_,source=config()
    day=datetime.now(ZoneInfo('Asia/Yekaterinburg')).strftime('%d.%m.%Y')
    q=select(Order,Supplier,Store).join(Supplier,Order.supplier_id==Supplier.id).join(Store,Order.store_id==Store.id).where(Order.id.in_(ids)).order_by(Order.id)
    data=db.execute(q.with_for_update() if lock else q).all()
    ensure(len(data)==len(set(ids)),'Обновите список заявок')
    groups={}
    orders={}
    for o,s,t in data:
        authorize(db,user,o)
        ensure(o.status=='accepted' and o.accepted_at and not o.transfer_id,f'№{o.id}: нужна принятая заявка без перемещения')
        ensure(s.active and s.saby_transfer,f'№{o.id}: включите перемещения для поставщика «{s.name}» или снимите выделение')
        ensure(t.active and t.id in MAP and key(t.name)==key(MAP[t.id][0]),f'Не подтверждён склад: {t.name}')
        g=groups.setdefault(t.id,dict(store=t.id,store_name=t.name,receiver=MAP[t.id][1],day=day,orders=[],items={}))
        g['orders'].append(dict(id=o.id,supplier=s.name))
        orders[o.id]=o
    q=select(ImportedPriceItem,ImportedPriceList).join(ImportedPriceList).where(
        ImportedPriceList.connection==source,ImportedPriceList.base_url==base,ImportedPriceList.point_id=='23109',
        ImportedPriceList.status!='deleted',ImportedPriceItem.present.is_(True))
    catalog={}
    codes=defaultdict(set)
    products=defaultdict(set)
    for i,c in db.execute(q):
        catalog[i.product_id]=(i,c)
        if i.nom_number:
            codes[i.nom_number].add(i.external_id)
            products[i.external_id].add(i.nom_number)
    seen=set()
    for line,p in db.execute(select(OrderItem,Product).join(Product).where(OrderItem.order_id.in_(ids)).order_by(OrderItem.id)):
        o=orders[line.order_id]
        seen.add(o.id)
        hint=f'№{o.id} · {p.name}: '
        ensure(p.active and p.supplier_id==o.supplier_id and p.id in catalog,hint+'проверьте привязку к прайсу РЦ')
        i,c=catalog[p.id]
        code=i.nom_number
        ensure(c.supplier_id==o.supplier_id and code and code.strip() and i.source_name and i.external_id,hint+'синхронизируйте прайс и проверьте поставщика')
        ensure(len(codes[code])==len(products[i.external_id])==1,hint+'конфликт кодов Saby')
        ensure(line.snapshot_unit==p.unit==i.confirmed_unit==i.source_unit and i.source_unit,hint+'проверьте единицу измерения')
        ensure(i.step and i.step>0 and line.quantity>0 and line.quantity%i.step==0,hint+'проверьте шаг количества')
        row=groups[o.store_id]['items'].setdefault(code,dict(code=code,name=i.source_name,unit=i.source_unit,qty=0))
        ensure((row['unit'],row['name'])==(i.source_unit,i.source_name),hint+'разные карточки с одним кодом')
        row['qty']+=line.quantity
    missing=set(ids)-seen
    ensure(not missing,'Без товаров: '+', '.join(map(str,sorted(missing))))
    for g in groups.values():
        g['items']=sorted(g['items'].values(),key=lambda x:x['code'])
        ensure(len(g['items'])<=2000,'Более 2000 позиций в перемещении')
        for row in g['items']:row['qty']=format(row['qty'].normalize(),'f')
        g['fingerprint']=hashlib.sha256(json.dumps(g,sort_keys=True).encode()).hexdigest()
    return list(groups.values()),orders

@router.post('/preview')
def preview(payload:Selection,user=Depends(get_current_user),db=Depends(get_db)):
    return plans(db,user,payload.ids)[0]

def dispatch(db,t,action):
    base,secret,_=config()
    body={k:t.snapshot[k] for k in ('day','store','receiver','items')}
    body['number']=t.number
    state='unknown'
    uid=None
    db.commit()
    try:
        r=httpx.post(base+'/api/v1/core/transfers/'+action,json=body,
                     headers={'Authorization':'Bearer '+secret},timeout=90,follow_redirects=False,trust_env=False)
        if action=='create' and (r.status_code in (401,404,422) or (r.status_code==503 and r.json().get('detail')=='Transfers disabled')):
            state='preflight_failed'
        elif r.status_code==200:
            reply=r.json()
            if reply['number']==t.number and reply['state'] in ('draft','posted','review','unknown','collision','preflight_failed'):
                state=reply['state']
                uid=reply.get('remote_id')
                if state in ('draft','posted') and not uid:state='unknown'
    except (httpx.HTTPError,ValueError,TypeError,KeyError):pass
    t=db.scalar(select(Transfer).where(Transfer.id==t.id).with_for_update().execution_options(populate_existing=True))
    if state=='preflight_failed' and action=='create' and not t.remote_id:
        for o in db.scalars(select(Order).where(Order.transfer_id==t.id)):o.transfer_id=None
        t.state=state
    elif t.state not in ('posted','preflight_failed') and (state!='unknown' or t.state=='sending' and action=='create'):
        if not t.remote_id or uid==t.remote_id:
            t.state=state
            t.remote_id=uid
    db.commit()
    return dict(number=t.number,state=t.state)

@router.post('/create')
def create(payload:Confirm,user=Depends(get_current_user),db=Depends(get_db)):
    groups,orders=plans(db,user,payload.ids,True)
    ensure(len(groups)==1 and groups[0]['fingerprint']==payload.fingerprint,'Состав или дата изменились. Повторите предпросмотр')
    g=groups[0]
    t=Transfer(store_id=g['store'],day=g['day'],actor=user.id,snapshot=g)
    db.add(t)
    db.flush()
    for o in orders.values():o.transfer_id=t.id
    return dispatch(db,t,'create')

@router.post('/check/{oid}')
def check(oid:int,user=Depends(get_current_user),db=Depends(get_db)):
    o=db.get(Order,oid)
    if not o:raise HTTPException(404,'Заявка не найдена')
    authorize(db,user,o)
    ensure(o.transfer_id,'Нет перемещения')
    return dispatch(db,db.get(Transfer,o.transfer_id),'check')
