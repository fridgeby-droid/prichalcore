from test_upgrade import env
from app.db import database
from app.db.models import Store,Supplier,Order,OrderItem,User,Product,ImportedPriceList,ImportedPriceItem
from app.api import transfers as tr
from datetime import datetime
from decimal import Decimal
from sqlalchemy import select
from unittest.mock import Mock
import httpx

def test_transfers(env,monkeypatch):
    client,_,_,auth,other=env
    monkeypatch.setenv('CORE_PRICE_LISTS_API_KEY','x'*36)
    monkeypatch.setenv('CORE_TRANSFERS_API_KEY','y'*36)
    post=Mock(side_effect=httpx.ReadTimeout('test'))
    monkeypatch.setattr(tr,'httpx',Mock(post=post,HTTPError=httpx.HTTPError))
    ids=[]
    with database.session_scope() as db:
        user=db.scalar(select(User).where(User.telegram_id==1))
        for sid in (11,12):
            store=Store(id=sid,name=tr.MAP[sid][0]);db.add(store)
            for k in range(2):
                supplier=Supplier(name=f'РЦ {sid}-{k}',saby_transfer=True)
                db.add(supplier);db.flush()
                p=Product(supplier_id=supplier.id,name='Сыр',unit='кг')
                c=ImportedPriceList(connection='prichal-ai',base_url='https://prichal-ai.bothost.tech',point_id='23109',external_id=str(supplier.id),supplier_id=supplier.id,name='test')
                o=Order(store_id=sid,supplier_id=supplier.id,status='accepted',accepted_at=datetime.utcnow(),created_by=user.id)
                db.add_all([p,c,o]);db.flush()
                ids.append(o.id)
                db.add(ImportedPriceItem(product_id=p.id,price_list_id=c.id,external_id='19',nom_number='001A',step=Decimal('0.1'),source_name='Сыр',source_unit='кг',confirmed_unit='кг'))
                db.add(OrderItem(order_id=o.id,product_id=p.id,snapshot_unit='кг',quantity=Decimal(k+1)/10))
    def call(path,p,h=auth):return client.post('/api/transfers/'+path,headers=h,json=p)
    assert call('preview',{'ids':ids},other).status_code==403
    r=call('preview',{'ids':ids})
    assert r.status_code==200,r.text
    a,b=r.json()
    assert a['items']==[dict(code='001A',qty='0.3',name='Сыр',unit='кг')] and a['receiver']==460 and b['receiver']==464
    data=dict(ids=ids[:2],fingerprint=a['fingerprint'])
    assert call('create',dict(data,fingerprint='stale')).status_code==409
    assert not post.called
    assert call('create',data).json()==dict(number='CORE-0001',state='unknown')
    assert call('create',data).status_code==409 and post.call_count==1
    post.side_effect=None
    post.return_value=httpx.Response(200,json=dict(number='CORE-0001',state='draft',remote_id='doc'))
    assert call('check/'+str(ids[0]),{}).json()['state']=='draft'
    assert post.call_args.args[0].endswith('/check')
    assert client.get('/api/orders/'+str(ids[1]),headers=auth).json()['transfer']['number']=='CORE-0001'
    with database.session_scope() as db:
        db.scalar(select(ImportedPriceItem).where(ImportedPriceItem.product_id==p.id)).nom_number=None
    assert call('preview',{'ids':ids[2:]}).status_code==409
