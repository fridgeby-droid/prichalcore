from types import SimpleNamespace
from unittest.mock import Mock
import httpx
import pytest
from fastapi import HTTPException
from app.api import metrics as m
from test_upgrade import env


def fixture():
    return dict(version=1,period='today',start='2026-12-18',end='2026-12-18',hour=8,
                timezone='Asia/Yekaterinburg',generated='2026-12-18T10:00:00+05:00',last_sync=None,
                stores=[dict(point=str(i),name=str(i)) for i in range(1,4)],
                rows=[dict(point=p,seller=s,label='A',checks=n,return_checks=1,returns='1.70',
                           revenue=v,fallback=0) for p,s,n,v in [
                    ('1','1',1,'12.5'),('2','2',3,'27.50'),('1','3',0,'0'),('1',None,1,'5')]])


def test_merge_and_weighted_average():
    emp=SimpleNamespace(employee_id=7,full_name='Анна',shared=False)
    data=m.report(m.Snapshot(**fixture()),{('seller','1'):emp,('seller','2'):emp,
        ('seller','3'):SimpleNamespace(shared=True,employee_id=None)})
    assert data['stores'][2]['totals'] is None
    assert data['totals']['returns']=='6.80'
    assert data['totals']['revenue']=='45.00'
    assert data['totals']['average']=='9.00'
    assert [r['kind'] for r in data['sellers']]==['employee','shared','unlinked']
    assert data['sellers'][0]['totals']['average']=='10.00'
    assert data['sellers'][1]['totals']['average'] is None


def test_admin_only(env,monkeypatch):
    client,_,_,admin,other=env
    load=Mock(return_value=m.Snapshot(**fixture()))
    monkeypatch.setattr(m,'fetch_report',load)
    url='/api/admin-center/metrics'
    assert client.get(url,headers=other).status_code==403
    load.assert_not_called()
    r=client.get(url,headers=admin)
    assert r.status_code==200 and r.json()['totals']['checks']==5


def test_duplicate_rejected(monkeypatch):
    data=fixture()
    data['rows']*=2
    monkeypatch.setenv('CORE_METRICS_API_KEY','m'*40)
    monkeypatch.setattr(m.httpx,'get',lambda *a,**kw:httpx.Response(200,json=data,request=httpx.Request('GET',a[0])))
    with pytest.raises(HTTPException) as err:
        m.fetch_report('today',False)
    assert err.value.status_code==502
