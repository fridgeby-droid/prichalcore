from test_upgrade import env,database,jpeg
from app.api import operations as op
from app.db.models import EmployeeStore,Store
from datetime import datetime,timezone,date
from decimal import Decimal
from sqlalchemy import select,func
A='/api/operations'

def test_forecast():
    day=date(2026,12,3)
    d={day-op.DAY:(Decimal('120'),3)}
    assert op.stats(d,day,None,20)['forecast'] is None
    d[day-2*op.DAY]=(Decimal('80'),2)
    assert op.stats(d,day,1000,20)['forecast']==3100
    assert not op.stats(d,day,None,20)['drops']

def test_passport(env,monkeypatch):
    c,f,i,a,s=env
    monkeypatch.setattr(op,'_s3_client',lambda:f)
    path=A+'/stores/'+str(i['sid'])
    assert c.get(A,headers=s).status_code==403
    assert c.get(path,headers=s).status_code==403
    assert c.get(A,headers=a).json()['stores']
    data={'revision':0,'phone':'123','equipment':'Кран'}
    assert c.put(path,headers=a,json=data).status_code==200
    assert c.put(path,headers=a,json=data).status_code==409
    assert c.get(path,headers=a).json()['fields']['equipment']=='Кран'
    assert c.post(path+'/files',headers=a,files={'file':('x.jpg',jpeg())}).is_success
    item=c.get(path,headers=a).json()['files'][0]
    assert item['url'].startswith('https://fake.invalid')
    assert c.delete(path+'/files/'+item['token'],headers=a).is_success
    assert not c.get(path,headers=a).json()['files']

def test_control(env,monkeypatch):
    c,_,i,a,s=env
    day=op.business()
    now=datetime.now(timezone.utc).isoformat()
    raw=dict(generated=now,last_sync=now,day=str(day),rows=[
        dict(point='1',day=str(day-(1+7*k)*op.DAY),checks=8,revenue='500' if not k else '1000') for k in range(5)])
    with database.session_scope() as db:
        e=db.get(op.Employee,i['other_employee'])
        e.position='manager'
        u=db.get(op.User,i['other'])
        u.role=u.role_key='manager'
        db.merge(EmployeeStore(store_id=i['sid'],employee_id=e.id))
        db.add(Store(name='Другая точка'))
        db.add(op.CoreDirectoryLink(kind='store',saby_id='1',store_id=i['sid'],updated_by=i['user']))
    monkeypatch.setattr(op,'acquire',lambda:raw)
    op.refresh()
    d=c.get(A,headers=s).json()
    assert len(d['stores'])==1 and d['stores'][0]['sales']['drops']==['revenue','average']
    assert c.put(A+'/rules',headers=s,json={}).status_code==403
    assert c.put(A+'/rules',headers=a,json={'tasks':True,'notify':True}).is_success
    url=A+'/stores/'+str(i['sid'])+'/journal'
    data=dict(kind='review',title='Сбой кассы',day=str(day-op.DAY))
    assert c.post(url,headers=a,json=data).is_success
    assert c.post(url,headers=a,json=data).status_code==409
    assert c.get(A,headers=s).json()['stores'][0]['review']=='В работе'
    op.process()
    op.process()
    with database.session_scope() as db:
        assert db.scalar(select(func.count()).select_from(op.TaskV2).where(op.TaskV2.title.like('Проверить снижение%')))==1
        assert db.scalar(select(func.count()).select_from(op.TelegramDeliveryLog).where(op.TelegramDeliveryLog.chat_id==2))==1

def test_stale_data(env):
    c,_,i,a,s=env
    old=op.business()-op.DAY
    with database.session_scope() as db:
        db.add(op.CoreDirectoryLink(kind='store',saby_id='7',store_id=i['sid'],updated_by=i['user']))
        op.put(db,'ops.ledger',dict(day=str(old),rows=[dict(day=str(old),point='7',checks=1,revenue='999')]))
    d=c.get(A,headers=a).json()
    assert d['stale'] and all(r['sales']['month'] is None for r in d['stores'])

def test_tracking(env):
    c,_,i,a,s=env
    path=A+'/stores/'+str(i['sid'])
    j=path+'/journal'
    equipment=dict(kind='asset',title='Насос',day=str(op.local().date()))
    assert c.post(j,json=equipment,headers=s).status_code==403
    asset=c.post(j,json=equipment,headers=a).json()['id']
    repair=c.post(j,json=dict(equipment,kind='repair',asset=asset,cost='155.12'),headers=a).json()['id']
    def close(t):return c.put(j+'/'+t+'/close',headers=a)
    assert close(asset).status_code==409
    assert close(repair).is_success and close(asset).is_success
    assert all(x['closed'] for x in c.get(path,headers=a).json()['journal'])
    assert c.post(j,json=dict(equipment,kind='repair',asset=asset),headers=a).status_code==409

def test_chart_gaps():
    day=date(2026,1,1)
    values=op.stats({day-op.DAY:(Decimal('100'),4),day:(Decimal('500'),8)},day,None,20)
    assert len(values['trend'])==14
    assert values['trend'][-1]==dict(date='2025-12-31',values=dict(average=25,checks=4,revenue=100))
    assert values['trend'][-2]['values'] is None
