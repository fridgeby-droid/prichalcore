from test_upgrade import env
from app.api import targets as t
from app.db import database
from app.db.models import User, UserStore, RolePermission, AppSetting
from decimal import Decimal
from sqlalchemy import select
from unittest.mock import Mock
import httpx


def test_rounding():
    assert t.progress(Decimal("100"),Decimal("0"),3)["daily"]=="33.34"
    assert t.progress(Decimal("100"),None,3)["daily"] is None
    assert t.progress(Decimal("100"),Decimal("105"),3)["remaining"]=="0.00"
    assert t.progress(Decimal("100"),Decimal("1"),0)["daily"] is None


def test_monthly(env,monkeypatch):
    client,_,_,admin,seller=env
    url='/api/targets'
    assert client.get(url,headers=seller).status_code==404
    with database.session_scope() as db:
        db.get(AppSetting,'module_states').value_json={'plans':True}
        uid=db.scalar(select(User.id).where(User.telegram_id==2))
        a=db.scalar(select(t.Store.id))
        other=t.Store(name='Other')
        db.add(other)
        db.flush()
        b=other.id
        db.add_all([UserStore(user_id=uid,store_id=a),t.CoreDirectoryLink(kind='store',saby_id='42',store_id=a,updated_by=uid)])
    facts=t.Facts(version=1,month='2026-12-01',today='2026-12-22',generated='2026-12-22T11:00:00Z',
                  last_sync=None,sales=[dict(point='42',revenue='700000',fallback=0)])
    monkeypatch.setattr(t,'fetch',Mock(return_value=facts))
    def save(changes,auth=admin):
        return client.put(url,headers=auth,json={'month':'2026-12-01','changes':[
            {'store_id':sid,'amount':amt,'revision':rev} for sid,amt,rev in changes]})
    assert save([(a,1,0)],seller).status_code==403
    for amt in ['-1','1.123',0]:
        assert save([(a,amt,0)]).status_code==422
    assert save([(a,'1000000.00',0),(b,'1200000',0)]).status_code==200
    assert save([(a,100,1),(b,500,0)]).status_code==409
    report=client.get(url,headers=seller).json()
    assert len(report['rows'])==1 and report['days']==10
    row=report['rows'][0]
    assert row['daily']=='30000.00' and row['percent']=='70.00' and not row['editable']
    assert report['plan_sum']=='1000000.00'
    assert client.get(url,headers=admin).json()['total']['percent'] is None
    monkeypatch.setattr(t,'fetch',Mock(side_effect=httpx.ReadTimeout('test')))
    assert client.get(url+'?month=2026-12-01',headers=seller).json()['rows'][0]['plan']=='1000000.00'
    assert client.get(url+'?month=2027-01-01',headers=seller).json()['rows'][0]['plan'] is None
    assert save([(a,None,1)]).status_code==200
    assert save([(a,300,0)]).status_code==409
    with database.session_scope() as db:
        db.get(RolePermission,('seller','targets.view')).access_level='hidden'
    assert client.get(url,headers=seller).status_code==403
