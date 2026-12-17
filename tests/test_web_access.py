from test_upgrade import env
from app.db import database
from app.db.models import Employee, WebAccount, WebSession, WebThrottle
from sqlalchemy import select

BASE='/api/web'
KEY='Sample-Password-27'
def test_web_access(env):
    c,_,ids,admin,seller=env
    eid=ids['other_employee']
    path=f'/api/admin-center/web/{eid}/'
    with database.session_scope() as db:
        db.get(Employee,eid).phone='8 (912) 000-01-02'
    data=dict(user_id=str(ids['other']),login='Seller17')
    assert c.post(path+'issue',headers=seller,json=data).status_code==403
    def issue():
        r=c.post(path+'issue',headers=admin,json=data)
        assert r.status_code==200,r.text
        return r.json()['temporary']
    def login(name='seller17',password=KEY,**kw):
        return c.post(BASE+'/login',json=dict(identifier=name,password=password,**kw))
    def auth(r):
        assert r.status_code==200,r.text
        return {'Authorization':'Bearer '+r.json()['token']}
    def me(h):
        return c.get(BASE+'/me',headers=h)
    temp=issue()
    assert login('SELLER17',temp).json()=={'change_required':True}
    assert login('seller17',temp,new_password='short').status_code==400
    h=auth(login('+79120000102',temp,new_password=KEY))
    assert me(h).json()['name']=='Seller'
    assert c.get('/api/auth/me',headers=h).status_code==401
    assert login(password=temp).status_code==401
    h2=auth(login())
    assert me(auth(login('9120000102'))).status_code==200
    with database.session_scope() as db:
        db.get(Employee,ids['employee']).phone='+7 912 0000102'
    assert login('89120000102').status_code==401
    assert not me(h).json()['phone_ready']
    h3=auth(c.post(BASE+'/password',headers=h,json=dict(password=KEY,new_password=KEY+'x')))
    assert me(h).status_code==me(h2).status_code==401
    assert c.post(BASE+'/logout',headers=h3).status_code==200
    assert me(h3).status_code==401
    h4=auth(login(password=KEY+'x'))
    assert c.post(path+'revoke',headers=admin,json={}).status_code==200
    assert me(h4).status_code==401
    h5=auth(login(password=KEY+'x'))
    issue()
    assert me(h5).status_code==401
    h6=auth(login(password=issue(),new_password=KEY))
    r=c.patch('/api/employees/'+str(eid),headers=admin,json={'employment_status':'fired'})
    assert r.status_code==200,r.text
    assert me(h6).status_code==401
    with database.session_scope() as db:
        assert not db.get(WebAccount,ids['other'])

def test_web_upgrade_cors(env):
    c,_,ids,admin,other=env
    for m in (WebSession,WebAccount,WebThrottle):
        m.__table__.drop(database.get_engine())
    from sqlalchemy import text
    with database.session_scope() as db:
        db.execute(text("DELETE FROM core_schema_versions WHERE version='web-1.7.33'"))
    database.init_db()
    database.init_db()
    for origin,code in [('https://core.prichal59.ru',200),('https://example.org',400)]:
        assert c.options(BASE+'/login',headers={'Origin':origin,'Access-Control-Request-Method':'POST'}).status_code==code
    with database.session_scope() as db:
        assert db.scalar(select(WebAccount)) is None


def test_workspace_identity_and_permissions(env):
    from app.api.web_access import derive, issue_session
    from main import web_app, get_current_user
    def guarded(dep):
        return dep.call is get_current_user or any(guarded(x) for x in dep.dependencies)
    assert all(guarded(r.dependant) for r in web_app.routes if r.path.startswith('/api/'))
    c,_,ids,admin,seller=env
    with database.session_scope() as db:
        a=WebAccount(user_id=ids['other'],employee_id=ids['other_employee'],
                     login='tester',password_hash=derive('Password-for-test'))
        db.add(a)
        db.flush()
        web={'Authorization':'Bearer '+issue_session(db,a.user_id)['token']}
    url=BASE+'/api/'
    assert c.get(url+'auth/me',headers=web).json()==c.get('/api/auth/me',headers=seller).json()
    assert c.get(url+'auth/me',headers=admin).status_code==401
    assert c.get(url+'admin-center/meta',headers=web).status_code==403
    assert c.post(url+'auth/telegram',json={}).status_code==404
    for method in ['GET','PATCH','POST','PUT','DELETE']:
        assert c.options(url+'orders',headers={'Origin':'https://core.prichal59.ru',
          'Access-Control-Request-Method':method,'Access-Control-Request-Headers':'authorization,content-type'}).status_code==200
    c.post(BASE+'/logout',headers=web)
    assert c.get(url+'orders',headers=web).status_code==401


def test_web_order_shared_with_telegram(env):
    from test_usability import setup_order
    from app.api.web_access import derive, issue_session
    c,_,ids,tg,_=env
    base,pid=setup_order(env)
    with database.session_scope() as db:
        db.add(WebAccount(user_id=ids['user'],employee_id=ids['employee'],
                          login='tester',password_hash=derive('Sample-password')))
        db.flush()
        web={'Authorization':'Bearer '+issue_session(db,ids['user'])['token']}
    r=c.post(BASE+'/api/orders',json={**base,'items':[{'product_id':pid,'quantity':'1.5'}]},headers=web)
    assert r.status_code==200,r.text
    path='/api/orders/'+str(r.json()['id'])
    assert c.get(path,headers=tg).json()['status']=='new'
    assert c.post('/api/orders',json={**base,'skip':True},headers=tg).status_code==409
    assert c.patch(path,headers=tg,json={'comment':'Проверено'}).status_code==200
    assert c.get(BASE+path,headers=web).json()['comment']=='Проверено'
    assert c.delete(BASE+path,headers=web).status_code==200
    assert c.get('/api/dashboard/badges',headers=tg).json().get('orders',0)==0



def test_new_web_employee_and_devices(env):
    c,_,ids,admin,seller=env
    with database.session_scope() as db:
        e=Employee(full_name="Веб сотрудник")
        db.add(e); db.flush()
        eid=e.id
    path=f'/api/admin-center/web/{eid}/issue'
    data=dict(user_id="",login="web-new",role="seller")
    assert c.post(path,headers=seller,json=data).status_code==403
    assert c.post(path,headers=admin,json={**data,"role":"bad"}).status_code==400
    res=c.post(path,headers=admin,json=data)
    assert res.status_code==200,res.text
    assert c.post(path,headers=admin,json=data).status_code==409
    origin={"Origin":"https://core.prichal59.ru"}
    r=c.post(BASE+"/login",headers=origin,json=dict(identifier=data["login"],password=res.json()["temporary"],new_password=KEY,remember="yes"))
    assert "HttpOnly" in r.headers["set-cookie"] and "Partitioned" in r.headers["set-cookie"]
    cookie={"Cookie":r.headers["set-cookie"].split(";")[0]}
    def resume(site=origin):
        return c.post(BASE+"/resume",headers={**site,**cookie},json={})
    assert resume({"Origin":"https://example.org"}).status_code==401
    assert resume().json()==r.json()
    h={"Authorization":"Bearer "+r.json()["token"]}
    profile=c.get(BASE+"/api/auth/me",headers=h).json()
    assert profile["telegram_id"] is None and profile["role"]=="seller"
    assert c.get(BASE+"/api/admin-center/meta",headers=h).status_code==403
    second=c.post(BASE+"/login",json=dict(identifier=data["login"],password=KEY))
    h2={"Authorization":"Bearer "+second.json()["token"]}
    sessions=c.get(BASE+"/sessions",headers=h2).json()
    assert len(sessions)==2
    target=next(s["id"] for s in sessions if not s["current"])
    assert c.post(BASE+"/sessions/revoke",headers=h2,json=dict(id=target)).status_code==200
    assert resume().status_code==401
    assert c.get(BASE+"/me",headers=h2).status_code==200
    assert c.post(BASE+"/sessions/revoke",headers=h2,json=dict(id="others")).status_code==200
    assert c.patch(f"/api/employees/{eid}",headers=admin,json={"employment_status":"fired"}).status_code==200
    assert c.get(BASE+"/me",headers=h2).status_code==401
