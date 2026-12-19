"""Network overview; AI data is fetched outside Core transactions."""
from calendar import monthrange
from collections import defaultdict
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from html import escape
import logging
import threading
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, AwareDatetime, ConfigDict
from sqlalchemy import select, func
from app.api.admin_center import admin_only,audit
from app.api.metrics import connection
from app.api.orders import _local_day_bounds,DONE_FOR_PROGRESS
from app.core.config import APP_TIMEZONE,S3_BUCKET,S3_PREFIX
from app.core.permissions import has_access,require_access,role_key,scope_store_ids
from app.core.security import get_current_user
from app.db.database import get_db,session_scope
from app.db.models import (Store,Employee,EmployeeStore,User,AppSetting,CoreDirectoryLink,TargetMonth,
    WorkShiftAssignment,Order,OrderScheduleRule,Supplier,Inspection,Violation,TaskV2,TaskAssignee,
    TaskTarget,TaskHistory,TelegramDeliveryLog)
from app.services.storage import _s3_client

def private(response:Response):
    response.headers['Cache-Control']='no-store'

router=APIRouter(prefix='/api/operations',dependencies=[Depends(private)])
TZ=ZoneInfo(APP_TIMEZONE)
DAY=timedelta(days=1)

class Daily(BaseModel):
    point:str
    day:date
    revenue:Decimal=Field(ge=0,allow_inf_nan=False)
    checks:int=Field(gt=0)

class Snapshot(BaseModel):
    version:Literal[1]
    complete:Literal[True]
    day:date
    generated:AwareDatetime
    last_sync:datetime|None
    rows:list[Daily]

class Rules(BaseModel):
    drop:int=Field(default=20,ge=5,le=90)
    notify:bool=False
    tasks:bool=False

class Passport(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra='forbid')
    revision:int=Field(ge=0)
    address:str=Field(default='',max_length=300)
    phone:str=Field(default='',max_length=80)
    hours:str=Field(default='',max_length=100)
    notes:str=Field(default='',max_length=3000)
    equipment:str=Field(default='',max_length=5000)
    repairs:str=Field(default='',max_length=5000)

def setting(db,key,lock=False):
    q=select(AppSetting).where(AppSetting.key==key)
    if lock:q=q.with_for_update().execution_options(populate_existing=True)
    return db.scalar(q)

def read(db,key):
    r=db.get(AppSetting,key)
    return r.value_json if r else {}

def put(db,key,value):
    row=db.get(AppSetting,key)
    if row:row.value_json=value
    else:db.add(AppSetting(key=key,value_json=value))

def scope(db,u,key,level='view'):
    if not has_access(db,u,key,level):return set()
    return set(scope_store_ids(db,u,key))

def check(db,u,sid,edit=False):
    if sid not in scope(db,u,'ops.view') or (edit and sid not in scope(db,u,'ops.edit','edit')):
        raise HTTPException(403,'Нет доступа к магазину')
    store=db.get(Store,sid)
    if not store or not store.active:raise HTTPException(404,'Магазин недоступен')
    return store

def stats(days,day,plan,threshold):
    def amounts(d):
        if d not in days:return None
        v,n=days[d]
        return dict(revenue=v,checks=n,average=round(v/n,2))
    yesterday=day-DAY
    prev=amounts(yesterday)
    base=[days[yesterday-7*i*DAY] for i in range(1,7) if yesterday-7*i*DAY in days]
    month=day.replace(day=1)
    values=[v for k,(v,n) in days.items() if month<=k<=day]
    closed=[v for k,(v,n) in days.items() if month<=k<day]
    fact=sum(values) if values else None
    forecast=round(sum(closed)*monthrange(day.year,day.month)[1]/len(closed),2) if closed and len(closed)==day.day-1 else None
    change={}
    if prev and len(base)>=3:
        gross=sum(v for v,n in base)
        count=sum(n for v,n in base)
        for k,ref in [('revenue',gross/len(base)),('checks',Decimal(count)/len(base)),('average',gross/count)]:
            if ref:change[k]=round((prev[k]/ref-1)*100,1)
    drops=[k for k,v in change.items() if v<=-threshold]
    hint=('Проверьте трафик и наличие ходовых товаров.' if 'checks' in drops else
          'Проверьте ассортимент и дополнительные продажи.' if 'average' in drops else 'Проверьте продажи и работу смены.')
    trend=[dict(date=str(day-i*DAY),values=amounts(day-i*DAY)) for i in range(14,0,-1)]
    return dict(trend=trend,today=amounts(day),yesterday=prev,month=fact,days=len(values),forecast=forecast,plan=plan,
        percent=round(fact*100/plan,1) if plan and fact is not None else None,change=change,
        sample=len(base),drops=drops,hint=hint if drops else None)

def ledger(raw):
    data=defaultdict(dict)
    for x in raw.get('rows',[]):
        data[x['point']][date.fromisoformat(x['day'])]=(Decimal(x['revenue']),x['checks'])
    return data

def local():
    return datetime.now(TZ)

def business():
    return (local()-timedelta(hours=8)).date()

def valid_sync(raw):
    if not raw.get('last_sync') or raw.get('day')!=str(business()):return False
    sync=datetime.fromisoformat(raw['last_sync'])
    if sync.tzinfo is None:sync=sync.replace(tzinfo=timezone.utc)
    return -300<=(local()-sync).total_seconds()<=7200

def acquire():
    base,key=connection()
    r=httpx.get(base+'/api/v1/core/operations',headers={'Authorization':'Bearer '+key},timeout=30,follow_redirects=False)
    r.raise_for_status()
    h=Snapshot.model_validate_json(r.content)
    if (not h.rows or h.day!=business() or any(not h.day-43*DAY<=x.day<=h.day for x in h.rows)
        or len({(x.point,x.day) for x in h.rows})!=len(h.rows)):
        raise ValueError('Incomplete daily ledger')
    return h.model_dump(mode='json')

def refresh():
    raw=acquire()
    with session_scope() as db:
        row=setting(db,'ops.control',True)
        old=read(db,'ops.ledger')
        if old and datetime.fromisoformat(old['generated'])>=datetime.fromisoformat(raw['generated']):return
        put(db,'ops.ledger',raw)
        row.value_json={**row.value_json,'error':False}

@router.post('/refresh')
def reload(user=Depends(admin_only)):
    try:refresh()
    except Exception:raise HTTPException(502,'Проверьте AI 0.3.65 и ключ показателей. Сводка сохранена.') from None
    return {'ok':True}

@router.put('/rules')
def rules(p:Rules,user=Depends(admin_only),db=Depends(get_db)):
    row=setting(db,'ops.control',True)
    row.value_json={**row.value_json,'rules':p.model_dump(),'actor':user.id}
    audit(db,user,'ops.rules','network',details=p.model_dump())
    db.commit()
    return {'ok':True}

LABELS={'revenue':'Выручка','average':'Средний чек','checks':'Чеки'}

def reason(m):
    return ' · '.join(f"{LABELS[k]} {m['change'][k]}%" for k in m['drops'])+'. '+m['hint']

def process():
    with session_scope() as db:
        control=setting(db,'ops.control',True).value_json
        config=Rules(**control.get('rules',{}))
        if not (config.notify or config.tasks) or control.get('error'):return
        raw=read(db,'ops.ledger')
        if not valid_sync(raw):return
        actor=db.get(User,control['actor'])
        if not actor or not actor.active or actor.status!='active' or role_key(actor)!='admin':return
        data=ledger(raw)
        day=business()
        for sid,name,point in db.execute(select(Store.id,Store.name,CoreDirectoryLink.saby_id)
                .join(CoreDirectoryLink,Store.id==CoreDirectoryLink.store_id)
                .where(Store.active.is_(True),CoreDirectoryLink.kind=='store')):
            m=stats(data[point],day,None,config.drop)
            if not m['drops']:continue
            key=f'ops.event.{sid}.{day-DAY}'
            event=read(db,key)
            if event.get('task') and not config.notify:continue
            managers=db.execute(select(Employee.id,User).join(User,User.id==Employee.user_id)
                .join(EmployeeStore,EmployeeStore.employee_id==Employee.id)
                .where(EmployeeStore.store_id==sid,Employee.active.is_(True),Employee.employment_status!='fired',
                    Employee.position=='manager',User.active.is_(True),User.status=='active')).all()
            receivers=[]
            for eid,u in managers:
                if sid not in scope(db,u,'ops.view') or sid not in scope(db,u,'metrics.view'):continue
                receivers.append(eid)
                dedupe=f'{key}.{u.id}'
                if config.notify and (u.telegram_id or 0)>0 and not db.scalar(select(TelegramDeliveryLog.id).where(TelegramDeliveryLog.dedupe_key==dedupe)):
                    from app.services.scheduler import _queue_alert
                    _queue_alert(db,dedupe,u.telegram_id,escape(f'{name} · {(day-DAY):%d.%m}\n'+reason(m)))
            if config.tasks and receivers and not event.get('task'):
                t=TaskV2(title=f'Проверить снижение продаж · {name} · {(day-DAY):%d.%m}',description=reason(m),
                    priority='medium',created_by=actor.id,deadline=datetime.utcnow()+DAY)
                db.add(t)
                db.flush()
                for e in receivers:
                    db.add(TaskTarget(task_id=t.id,target_type='employee',employee_id=e))
                    db.add(TaskAssignee(task_id=t.id,employee_id=e,source_store_id=sid,status='new'))
                db.add(TaskHistory(task_id=t.id,user_id=actor.id,action='created',details_json={'source':'ops','store':sid}))
                put(db,key,{'task':t.id})

_running=threading.Lock()
def tick():
    if local().minute%5 or not _running.acquire(False):return
    def job():
        try:
            try:refresh()
            except Exception:
                with session_scope() as db:
                    c=setting(db,'ops.control',True)
                    c.value_json={**c.value_json,'error':True}
                logging.getLogger(__name__).warning('Operations snapshot unavailable')
                return
            process()
        except Exception:logging.getLogger(__name__).exception('Operations worker failed')
        finally:_running.release()
    threading.Thread(target=job,daemon=True,name='network-overview').start()

@router.get('')
def overview(user=Depends(get_current_user),db=Depends(get_db)):
    require_access(db,user,'ops.view')
    ids=scope(db,user,'ops.view')
    control=read(db,'ops.control')
    rules=Rules(**control.get('rules',{}))
    raw=read(db,'ops.ledger')
    data=ledger(raw) if raw.get('day')==str(business()) else defaultdict(dict)
    now=local()
    day=business()
    financial=ids & scope(db,user,'metrics.view')
    visible=financial & scope(db,user,'targets.view') if read(db,'module_states').get('plans') else set()
    plans=dict(db.execute(select(TargetMonth.store_id,TargetMonth.amount).where(
        TargetMonth.store_id.in_(visible),TargetMonth.month==day.replace(day=1))).all()) if visible else {}
    stores={}
    for sid,name,point in db.execute(select(Store.id,Store.name,CoreDirectoryLink.saby_id)
           .outerjoin(CoreDirectoryLink,(CoreDirectoryLink.store_id==Store.id)&(CoreDirectoryLink.kind=='store'))
           .where(Store.active.is_(True),Store.id.in_(ids)).order_by(Store.name)):
        m=stats(data[point],day,plans.get(sid),rules.drop) if sid in financial else None
        stores[sid]=dict(id=sid,name=name,sales=m,shift=None,missing=None,tasks=None,violations=None,inspection=None)
    ids=set(stores)
    keys={f'ops.journal.{sid}':sid for sid in ids}
    for key,body in db.execute(select(AppSetting.key,AppSetting.value_json).where(AppSetting.key.in_(keys))):
        sid=keys[key]
        entries=body.get('entries',[])
        stores[sid]['repairs']=sum(1 for x in entries if x['kind']=='repair' and not x['closed'])
        if sid in financial:
            review=next((x for x in entries if x['kind']=='review' and x['day']==str(day-DAY)),None)
            if review:stores[sid]['review']='Разобрано' if review['closed'] else 'В работе'
    allowed=ids & scope(db,user,'schedule.stores')
    if allowed:
        for sid in allowed:stores[sid]['shift']=[]
        for sid,name in db.execute(select(WorkShiftAssignment.store_id,Employee.full_name)
            .join(Employee,Employee.id==WorkShiftAssignment.employee_id).where(WorkShiftAssignment.store_id.in_(allowed),
                WorkShiftAssignment.work_date==day,WorkShiftAssignment.shift_type==('day' if 8<=now.hour<20 else 'night'))):
            stores[sid]['shift'].append(name)
    allowed=ids & scope(db,user,'tasks.control')
    if allowed:
        for sid in allowed:stores[sid]['tasks']=0
        for sid,n in db.execute(select(TaskAssignee.source_store_id,func.count(func.distinct(TaskV2.id)))
            .join(TaskV2,TaskV2.id==TaskAssignee.task_id).where(TaskAssignee.source_store_id.in_(allowed),
                TaskV2.cancelled.is_(False),TaskV2.deadline<datetime.utcnow(),
                TaskAssignee.status.notin_(['done','cancelled','review'])).group_by(TaskAssignee.source_store_id)):
            stores[sid]['tasks']=n
    allowed=ids & scope(db,user,'inspections.control')
    if allowed:
        for sid in allowed:stores[sid]['violations']=0
        for sid,n in db.execute(select(Violation.store_id,func.count()).where(Violation.store_id.in_(allowed),
                Violation.status=='open').group_by(Violation.store_id)):
            stores[sid]['violations']=n
        last=select(Inspection.store_id,Inspection.score,Inspection.completed_at,func.row_number().over(
            partition_by=Inspection.store_id,order_by=Inspection.completed_at.desc()).label('rn')).where(
                Inspection.store_id.in_(allowed),Inspection.status=='completed').subquery()
        for sid,score,at,_ in db.execute(select(last).where(last.c.rn==1)):
            stores[sid]['inspection']={'score':score,'at':at}
    allowed=ids & scope(db,user,'orders.list') & scope(db,user,'orders.schedule_view')
    if allowed:
        a,b=_local_day_bounds(now.date())
        for sid in allowed:stores[sid]['missing']=[]
        R=OrderScheduleRule
        for sid,name in db.execute(select(R.store_id,Supplier.name).join(Supplier,Supplier.id==R.supplier_id)
            .where(R.store_id.in_(allowed),R.active.is_(True),R.schedule_type=='order',R.weekday==now.weekday(),
                Supplier.active.is_(True),Supplier.deadline_time!='',Supplier.deadline_time<=now.strftime('%H:%M'),
                ~select(Order.id).where(Order.store_id==R.store_id,Order.supplier_id==R.supplier_id,
                    Order.created_at>=a,Order.created_at<b,Order.status.in_(DONE_FOR_PROGRESS)).exists())):
            stores[sid]['missing'].append(name)
    return dict(day=day,stores=list(stores.values()),rules=rules if role_key(user)=='admin' else None,
        stale=control.get('error',False) or not valid_sync(raw),sync=raw.get('last_sync'),updated=raw.get('generated'))

def object_key(token):
    return (S3_PREFIX or 'core/photos').strip('/')+'/passports/'+token

@router.get('/stores/{sid}')
def passport(sid:int,user=Depends(get_current_user),db=Depends(get_db)):
    store=check(db,user,sid)
    p=read(db,f'ops.store.{sid}') or Passport(revision=0).model_dump()
    result=dict(name=store.name,code=store.code,fields=p,edit=sid in scope(db,user,'ops.edit','edit'),files=[])
    result['journal']=journal(db,user,sid)
    result['date']=str(local().date())
    result['previous']=str(business()-DAY)
    for f in read(db,f'ops.files.{sid}') or []:
        try:url=_s3_client().generate_presigned_url('get_object',Params={'Bucket':S3_BUCKET,'Key':object_key(f['token'])},ExpiresIn=600)
        except Exception:url=None
        result['files'].append(dict(**f,url=url))
    if sid in scope(db,user,'employees.view'):
        result['staff']=[dict(name=e.full_name,position=e.position) for e in db.scalars(select(Employee)
            .join(EmployeeStore,EmployeeStore.employee_id==Employee.id).where(EmployeeStore.store_id==sid,
                Employee.active.is_(True),Employee.employment_status!='fired').order_by(Employee.full_name))]
    if sid in scope(db,user,'schedule.stores'):
        result['schedule']=[dict(day=d,shift=t,name=n) for d,t,n in db.execute(select(
            WorkShiftAssignment.work_date,WorkShiftAssignment.shift_type,Employee.full_name)
            .outerjoin(Employee,Employee.id==WorkShiftAssignment.employee_id).where(WorkShiftAssignment.store_id==sid,
            WorkShiftAssignment.work_date.between(business(),business()+6*DAY)).order_by(
                WorkShiftAssignment.work_date,WorkShiftAssignment.shift_type))]
    if sid in scope(db,user,'orders.list'):
        result['orders']=[dict(id=i,at=a,status=s,name=n) for i,a,s,n in db.execute(
            select(Order.id,Order.created_at,Order.status,Supplier.name).join(Supplier,Supplier.id==Order.supplier_id)
            .where(Order.store_id==sid,Order.status!='deleted').order_by(Order.created_at.desc()).limit(30))]
    if sid in scope(db,user,'inspections.history'):
        result['reviews']=[dict(at=a,score=v) for a,v in db.execute(select(Inspection.completed_at,Inspection.score)
            .where(Inspection.store_id==sid,Inspection.status=='completed').order_by(Inspection.completed_at.desc()).limit(30))]
    if sid in scope(db,user,'inspections.control'):
        result['issues']=[dict(title=t,status=s,at=a) for t,s,a in db.execute(select(Violation.title,Violation.status,Violation.created_at)
            .where(Violation.store_id==sid).order_by(Violation.created_at.desc()).limit(30))]
    return result

@router.put('/stores/{sid}')
def save(sid:int,p:Passport,user=Depends(get_current_user),db=Depends(get_db)):
    check(db,user,sid,True)
    setting(db,'ops.control',True)
    key=f'ops.store.{sid}'
    if read(db,key).get('revision',0)!=p.revision:raise HTTPException(409,'Паспорт уже изменён. Откройте его заново.')
    p.revision+=1
    put(db,key,p.model_dump())
    audit(db,user,'ops.store','store',sid,{'revision':p.revision})
    db.commit()
    return p

@router.post('/stores/{sid}/files')
def upload(sid:int,file:UploadFile,user=Depends(get_current_user),db=Depends(get_db)):
    check(db,user,sid,True)
    data=file.file.read(10*1024*1024+1)
    if len(data)>10*1024*1024:raise HTTPException(413,'Файл больше 10 МБ')
    pdf=data.startswith(b'%PDF-')
    if not pdf:
        from app.services.media import normalize
        try:data=normalize(data)[0]
        except Exception:raise HTTPException(422,'Нужны PDF, JPEG, PNG или WebP') from None
    token=uuid4().hex
    try:_s3_client().put_object(Bucket=S3_BUCKET,Key=object_key(token),Body=data,
        ContentType='application/pdf' if pdf else 'image/jpeg',ContentDisposition='attachment' if pdf else 'inline')
    except Exception:raise HTTPException(502,'Не удалось сохранить файл в S3') from None
    setting(db,'ops.control',True)
    key=f'ops.files.{sid}'
    put(db,key,[dict(token=token,name=(file.filename or 'Файл')[:120],pdf=pdf)]+list(read(db,key)))
    audit(db,user,'ops.upload','store',sid,{'token':token})
    db.commit()
    return {'ok':True}

@router.delete('/stores/{sid}/files/{token}')
def detach(sid:int,token:str,user=Depends(get_current_user),db=Depends(get_db)):
    check(db,user,sid,True)
    setting(db,'ops.control',True)
    key=f'ops.files.{sid}'
    put(db,key,[x for x in read(db,key) if x['token']!=token])
    audit(db,user,'ops.detach','store',sid,{'token':token})
    db.commit()
    return {'ok':True}

class JournalEntry(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    kind:Literal['asset','repair','review']
    title:str=Field(min_length=1,max_length=150)
    detail:str=Field(default='',max_length=1200)
    asset:str|None=Field(default=None,pattern='^[a-f0-9]{32}$')
    cost:Decimal|None=Field(default=None,ge=0,max_digits=12,decimal_places=2)
    day:date

def journal(db,user,sid):
    values=read(db,f'ops.journal.{sid}').get('entries',[])
    finance=sid in scope(db,user,'metrics.view')
    return [v for v in values if finance or v['kind']!='review']

@router.post('/stores/{sid}/journal')
def add_entry(sid:int,p:JournalEntry,user=Depends(get_current_user),db=Depends(get_db)):
    check(db,user,sid,True)
    if p.kind=='review' and sid not in scope(db,user,'metrics.view'):
        raise HTTPException(403,'Нет доступа к показателям')
    if p.day>local().date():raise HTTPException(422,'Выберите сегодняшнюю или прошедшую дату')
    setting(db,'ops.control',True)
    key=f'ops.journal.{sid}'
    rows=read(db,key).get('entries',[])
    if p.asset and (p.kind!='repair' or not any(e['id']==p.asset and e['kind']=='asset' and not e['closed'] for e in rows)):
        raise HTTPException(409,'Оборудование не найдено или списано')
    item=dict(**p.model_dump(mode='json'),id=uuid4().hex,closed=False,created=datetime.utcnow().isoformat())
    if p.kind=='review':
        day=business()
        point=db.scalar(select(CoreDirectoryLink.saby_id).where(CoreDirectoryLink.kind=='store',CoreDirectoryLink.store_id==sid))
        raw=read(db,'ops.ledger')
        cfg=Rules(**read(db,'ops.control').get('rules',{}))
        m=stats(ledger(raw)[point],day,None,cfg.drop)
        if p.day!=day-DAY or not m['drops'] or not valid_sync(raw):
            raise HTTPException(409,'Обновите сводку: нет актуального отклонения за этот день')
        if any(e['kind']=='review' and e['day']==item['day'] for e in rows):
            raise HTTPException(409,'Разбор за этот день уже создан')
        item['signal']=reason(m)
    put(db,key,{'entries':[item,*rows]})
    audit(db,user,'ops.journal.add','store',sid,{'id':item['id'],'kind':p.kind})
    db.commit()
    return item

@router.put('/stores/{sid}/journal/{entry_id}/close')
def close_entry(sid:int,entry_id:str,user=Depends(get_current_user),db=Depends(get_db)):
    check(db,user,sid,True)
    setting(db,'ops.control',True)
    key=f'ops.journal.{sid}'
    rows=read(db,key).get('entries',[])
    item=next((x for x in journal(db,user,sid) if x['id']==entry_id),None)
    if not item:raise HTTPException(404,'Запись не найдена')
    if item['closed']:return item
    if item['kind']=='asset' and any(e['asset']==entry_id and not e['closed'] for e in rows):
        raise HTTPException(409,'Сначала завершите ремонт')
    updated=dict(item,closed=True,finished=datetime.utcnow().isoformat())
    put(db,key,{'entries':[updated if x['id']==entry_id else x for x in rows]})
    audit(db,user,'ops.journal.close','store',sid,{'id':entry_id})
    db.commit()
    return updated
