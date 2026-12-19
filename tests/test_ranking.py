from unittest.mock import Mock
from sqlalchemy import select
from app.api import ranking as r
from app.db import database
from app.db.models import User, UserStore, RolePermission
from test_upgrade import env
from test_metrics import fixture


def test_rank():
    rows=[{'v':x} for x in ('1.00','1.0','0',None,'11')]
    assert [x['places']['v'] for x in r.rank(rows,['v'])]==[2,2,3,None,1]


def test_sales_scope(env,monkeypatch):
    client,_,_,admin,seller=env
    url='/api/ratings/sales'
    data=fixture()
    data.update(period='month',start='2026-12-01')
    data['rows'][2].update(checks=2,revenue='17.50')
    data['rows'].append(dict(data['rows'][0],seller='4',revenue='100'))
    load=Mock(return_value=r.metrics.Snapshot(**data))
    monkeypatch.setattr(r.metrics,'fetch_report',load)
    assert client.get(url,headers=seller).status_code==404
    with database.session_scope() as db:
        db.get(r.AppSetting,'module_states').value_json={'ratings':True,'plans':True}
        uid=db.scalar(select(User.id).where(User.telegram_id==2))
        eid=db.scalar(select(r.Employee.id).where(r.Employee.user_id==uid))
        sid=db.scalar(select(r.Store.id))
        other=r.Store(name='Secret')
        db.add(other)
        db.flush()
        db.add_all([UserStore(user_id=uid,store_id=sid),
            r.Link(kind='store',saby_id='1',store_id=sid,updated_by=uid),
            r.Link(kind='store',saby_id='2',store_id=other.id,updated_by=uid),
            r.Link(kind='seller',saby_id='1',employee_id=eid,updated_by=uid),
            r.Link(kind='seller',saby_id='3',employee_id=eid,updated_by=uid),
            r.Link(kind='seller',saby_id='4',shared=True,updated_by=uid),
            r.TargetMonth(store_id=sid,month=r.metrics.date(2026,12,1),amount=150,revision=1,updated_by=uid)])
    d=client.get(url,headers=seller).json()
    assert len(d['stores'])==1 and 'Secret' not in str(d)
    assert d['stores'][0]['percent']=='90.00'
    assert d['all_staff']['omitted']==2
    mine=d['all_staff']['rows'][0]
    assert mine['mine'] and mine['average']=='10.00' and mine['revenue']=='30.00'
    assert len(client.get(url,headers=admin).json()['stores'])==2
    with database.session_scope() as db:
        db.get(RolePermission,('seller','targets.view')).access_level='hidden'
    assert client.get(url,headers=seller).json()['stores'][0]['percent'] is None
    with database.session_scope() as db:
        db.get(RolePermission,('seller','ranking.view')).access_level='hidden'
    load.reset_mock()
    assert client.get(url,headers=seller).status_code==403
    load.assert_not_called()
