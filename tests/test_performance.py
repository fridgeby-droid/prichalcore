from test_upgrade import env
from app.api import performance as p
from app.db import database
from app.db.models import User, UserStore, RolePermission
from unittest.mock import Mock
from sqlalchemy import select
from test_metrics import fixture


def detail():
    def row(day,amount):
        return dict(point='1',day=day,shift='DAY',checks=1,return_checks=0,fallback=0,revenue=amount,returns=0)
    def shift(status,day):
        return dict(day=day,point='1',store='А',shift='DAY',events=2,revenue='20.50',status=status,
                    started_at=day+'T09:00:00Z',ended_at=day+'T12:00:00Z')
    return p.Detail(version=1,today='2026-01-03',shift='DAY',generated='2026-01-03T10:00:00Z',
      timezone='Asia/Yekaterinburg',sellers=['11'],points=None,
      rows=[row('2025-12-01',10),row('2025-12-04',100),row('2026-01-02',15),row('2026-01-03',5)],
      shifts=[shift('AUTO','2026-01-03'),shift('AUTO','2026-01-02'),shift('REVIEW','2026-01-01')])


def test_periods():
    data=p.summarize(detail(),{})
    assert data['current']['revenue']=='5.00' and data['month']['average']=='10.00'
    assert data['change']=='50.0' and data['count']==1 and data['per_shift']=='20.50'
    assert len(data['daily'])==3 and data['daily'][0]['totals'] is None


def test_scope_and_links(env,monkeypatch):
    client,_,_,admin,seller=env
    url='/api/performance/'
    load=Mock(return_value=detail())
    monkeypatch.setattr(p,'fetch',load)
    monkeypatch.setattr(p.m,'fetch_report',lambda *a:p.m.Snapshot(**fixture()))
    with database.session_scope() as db:
        u=db.scalar(select(User).where(User.telegram_id==2))
        eid=db.scalar(select(p.Employee.id).where(p.Employee.user_id==u.id))
        sid=db.scalar(select(p.Store.id))
        db.add_all([p.Link(kind='seller',saby_id='11',employee_id=eid,updated_by=u.id),
                    p.Link(kind='seller',saby_id='12',shared=True,updated_by=u.id),
                    p.Link(kind='store',saby_id='1',store_id=sid,updated_by=u.id)])
    assert client.get(url+'team',headers=seller).status_code==403
    assert client.get(url+'personal?employee_id=999',headers=seller).status_code==403
    load.assert_not_called()
    assert client.get(url+'personal',headers=seller).json()['linked']
    load.assert_called_once_with({'11'},None,False)
    with database.session_scope() as db:
        u=db.scalar(select(User).where(User.telegram_id==2))
        u.role=u.role_key='manager'
        db.add(UserStore(user_id=u.id,store_id=sid))
    r=client.get(url+'team',headers=seller)
    assert r.status_code==200 and len(r.json()['stores'])==1 and r.json()['totals']['checks']==2
    assert client.get(url+'personal',headers=seller).status_code==200
    load.assert_called_with({'11'},{'1'},False)
    assert client.get(url+'personal?point=2',headers=seller).status_code==403
    assert client.get(url+'personal?point=1',headers=admin).status_code==200
    assert client.get(url+'personal?employee_id=999',headers=seller).status_code==403
    with database.session_scope() as db:
        db.get(RolePermission,('manager','metrics.view')).access_level='hidden'
    assert client.get(url+'team',headers=seller).status_code==403
    assert client.get(url+'personal',headers=seller).status_code==403
