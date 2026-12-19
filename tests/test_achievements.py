from test_upgrade import env,database,select
from app.db.models import CoreDirectoryLink,BadgeState,EarnedBadge,AppSetting
from app.services import achievements as svc
from datetime import datetime,timezone,date
A='/api/achievements'

def test_awards(env,monkeypatch):
    c,_,i,admin,seller=env
    def get(path,h=admin):return c.get(A+path,headers=h).json()
    assert c.get(A+'/admin',headers=seller).status_code==403
    assert c.put(A+'/admin',headers=admin,json=dict(enabled=True,notify=True)).is_success
    with database.session_scope() as db:
        db.add(CoreDirectoryLink(kind='seller',saby_id='5',employee_id=i['other_employee'],updated_by=i['user']))
        db.add(CoreDirectoryLink(kind='store',saby_id='6',store_id=i['sid'],updated_by=i['user']))
        db.merge(AppSetting(key='module_states',value_json={'ratings':True}))
    h=svc.History(version=1,today=date.today(),generated=datetime.now(timezone.utc),sales=[
        dict(point='6',seller='5',revenue='1000000',checks=50,month=date.today().replace(day=1))],work=[])
    monkeypatch.setattr(svc,'fetch',lambda:h)
    assert svc.refresh(True)>=2
    with database.session_scope() as db:
        assert set(db.scalars(select(EarnedBadge.notice)))=={'silent'}
        db.get(BadgeState,1).attempted=None
    assert svc.refresh(True)==0
    d=get('/collection',seller)
    assert d['xp']>0 and len(d['history'])>=2
    assert get('/contests')['rows'][0]['average']=='20000.00'
    assert get('/board')['people'][0]['xp']==d['xp']
    p=dict(name='Unique',icon='⭐',description='Hidden',xp=77,rule='manual',target=1,rarity='Редкая',secret=True)
    assert c.put(A+'/admin/badge',headers=admin,json=p).is_success
    assert {'secret':True} in get('/collection',seller)['pending']
    b=get('/admin')['badges'][-1]
    path=A+f"/manual?employee_id={i['other_employee']}&badge_id={b['id']}&revision=1"
    assert c.post(path,headers=seller).status_code==403
    assert c.post(path,headers=admin).is_success
    assert c.post(path,headers=admin).status_code==409
    assert c.put(A+f"/admin/badge?badge_id={b['id']}&revision=1",headers=admin,json=dict(p,xp=99)).is_success
    assert get('/collection',seller)['xp']==d['xp']+77
    sent=[]
    monkeypatch.setattr(svc,'send_message',lambda *args:sent.append(args))
    assert svc.deliver() and not svc.deliver()
    assert len(sent)==1 and sent[0][0]==2 and '77 XP' in sent[0][1]
    with database.session_scope() as db:
        db.get(BadgeState,1).attempted=None
    def fail():raise TimeoutError()
    monkeypatch.setattr(svc,'fetch',fail)
    assert c.post(A+'/admin/refresh',headers=admin).status_code==502
    assert get('/collection',seller)['xp']==d['xp']+77
    assert get('/collection',seller)['stale']
