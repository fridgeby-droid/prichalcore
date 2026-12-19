from datetime import datetime,date,timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel,Field,ConfigDict,model_validator
from sqlalchemy import select,func,update,or_

from app.api.admin_center import admin_only,audit
from app.api import targets
from app.core.config import S3_BUCKET,S3_PREFIX
from app.core.permissions import current_employee,assigned_store_ids,require_access,has_access
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import (Badge, EarnedBadge, BadgeState, Employee, EmployeeStore, EmployeeNotificationPreference,
                           Store, CoreDirectoryLink, TargetMonth, AppSetting)
from app.services import achievements as svc
from app.services.storage import _s3_client


def private(response:Response):
    response.headers['Cache-Control']='no-store'


router=APIRouter(prefix='/api/achievements',dependencies=[Depends(private)])


def day():
    return (datetime.now(ZoneInfo('Asia/Yekaterinburg'))-timedelta(hours=8)).date()


def enabled(db):
    s=db.get(BadgeState,1)
    if not s.enabled:raise HTTPException(404,'Достижения отключены')
    return s


class Definition(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra='forbid')
    name:str=Field(min_length=1,max_length=70)
    description:str=Field(min_length=1,max_length=240)
    icon:str=Field(min_length=1,max_length=12)
    image:str|None=Field(default=None,pattern=r'^[0-9a-f]{32}$')
    xp:int=Field(ge=1,le=10000,strict=True)
    rule:str
    target:int=Field(ge=1,le=10**12,strict=True)
    rarity:str
    secret:bool=False
    active:bool=True
    start:date|None=None
    end:date|None=None

    @model_validator(mode='after')
    def validate_rule(self):
        if self.rule not in svc.RULES or self.rarity not in svc.RARITIES:raise ValueError('Неизвестное условие или редкость')
        if self.end and self.start and self.end<self.start:raise ValueError('Неверные даты')
        return self


class Settings(BaseModel):
    enabled:bool
    notify:bool


def key(image):
    return (S3_PREFIX or 'core/photos').strip('/')+'/badges/'+image+'.jpg'


def decorate(c):
    c=dict(c)
    if c.get('image'):
        try:
            c['url']=_s3_client().generate_presigned_url('get_object',Params={'Bucket':S3_BUCKET,'Key':key(c['image'])},ExpiresIn=900)
        except Exception:pass
    return c


@router.post('/admin/image')
def image(file:UploadFile,user=Depends(admin_only)):
    from app.services.media import normalize
    payload=file.file.read(5*1024*1024+1)
    if len(payload)>5*1024*1024:raise HTTPException(413,'Изображение больше 5 МБ')
    try:thumb=normalize(payload)[1]
    except Exception:raise HTTPException(422,'Выберите изображение JPEG, PNG или WebP') from None
    token=uuid4().hex
    try:_s3_client().put_object(Bucket=S3_BUCKET,Key=key(token),Body=thumb,ContentType='image/jpeg')
    except Exception:raise HTTPException(502,'Не удалось сохранить значок в S3') from None
    return decorate({'image':token})


@router.get('/admin')
def admin(user=Depends(admin_only),db=Depends(get_db)):
    s=db.get(BadgeState,1)
    problems=db.scalar(select(func.count()).select_from(EarnedBadge).where(EarnedBadge.notice.in_(['failed','sending'])))
    return dict(enabled=s.enabled,notify=s.notify,updated=s.updated,error=s.error,problems=problems,
                rules=svc.RULES,rarities=svc.RARITIES,
                badges=[dict(id=b.id,revision=b.revision,**decorate(b.config)) for b in db.scalars(select(Badge).order_by(Badge.id))])


@router.put('/admin')
def settings(p:Settings,user=Depends(admin_only),db=Depends(get_db)):
    s=svc.locked(db)
    s.enabled=p.enabled
    s.notify=p.notify
    if not s.enabled or not s.notify:
        db.execute(update(EarnedBadge).where(EarnedBadge.notice=='pending').values(notice='silent'))
    audit(db,user,'badges.settings','badges',1,p.model_dump())
    db.commit()
    return {'ok':True}


@router.post('/admin/refresh')
def refresh(user=Depends(admin_only),db=Depends(get_db)):
    enabled(db)
    db.rollback()
    try:return {'new':svc.refresh(True)}
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Не удалось обновить достижения. Прежние награды сохранены.') from None


@router.put('/admin/badge')
def save(p:Definition,badge_id:int=0,revision:int=0,user=Depends(admin_only),db=Depends(get_db)):
    svc.locked(db)
    b=db.get(Badge,badge_id) if badge_id else Badge(revision=0)
    if not b or b.revision!=revision:raise HTTPException(409,'Обновите список наград')
    b.config=p.model_dump(mode='json')
    b.revision+=1
    db.add(b)
    db.flush()
    audit(db,user,'badges.save','badge',b.id,b.config)
    db.commit()
    return {'ok':True}


def allowed(db,user,grant=False):
    keyname='badges.grant' if grant else 'badges.view'
    scope=require_access(db,user,keyname,'edit' if grant else 'view')['data_scope']
    me=current_employee(db,user)
    mine=me.id if me else None
    q=select(Employee.id,Employee.full_name).where(Employee.active.is_(True),Employee.employment_status!='fired')
    if scope=='own':
        q=q.where(Employee.id==mine)
    if scope=='stores':
        assigned=assigned_store_ids(db,user)
        q=q.where(or_(Employee.id==mine,Employee.id.in_(select(EmployeeStore.employee_id).where(
            EmployeeStore.store_id.in_(assigned)))))
    if grant and mine and not has_admin(user):q=q.where(Employee.id!=mine)
    return mine,dict(db.execute(q.order_by(Employee.full_name)).all())


def has_admin(user):
    from app.core.permissions import role_key
    return role_key(user)=='admin'


def level(xp):
    i=max(i for i,(n,_) in enumerate(svc.LEVELS) if xp>=n)
    return dict(number=i+1,name=svc.LEVELS[i][1],start=svc.LEVELS[i][0],
                next=svc.LEVELS[i+1][0] if i+1<len(svc.LEVELS) else None)


@router.get('/board')
def board(user=Depends(get_current_user),db=Depends(get_db)):
    require_access(db,user,'badges.view')
    if not db.get(BadgeState,1).enabled:return {'enabled':False}
    mine,people=allowed(db,user)
    points=dict(db.execute(select(EarnedBadge.employee_id,func.sum(EarnedBadge.xp)).where(
        EarnedBadge.employee_id.in_(people.keys())).group_by(EarnedBadge.employee_id)).all())
    rows=[dict(id=e,name=n,mine=e==mine,xp=points.get(e,0),level=level(points.get(e,0))) for e,n in people.items()]
    rows.sort(key=lambda r:-r['xp'])
    places={v:i+1 for i,v in enumerate(sorted(set(points.values()),reverse=True))}
    for r in rows:r['place']=places.get(r['xp'])
    return dict(enabled=True,people=rows,mine=mine,can_grant=has_access(db,user,'badges.grant','edit'))


@router.get('/collection')
def collection(employee_id:int|None=None,user=Depends(get_current_user),db=Depends(get_db)):
    require_access(db,user,'badges.view')
    s=db.get(BadgeState,1)
    if not s.enabled:return {'enabled':False}
    me=current_employee(db,user)
    mine=me.id if me else None
    eid=employee_id if employee_id is not None else mine
    if eid is None:return {'enabled':True,'missing':True}
    if eid!=mine and eid not in allowed(db,user)[1]:raise HTTPException(403,'Нет доступа к коллекции')
    earned=list(db.scalars(select(EarnedBadge).where(EarnedBadge.employee_id==eid)
                          .order_by(EarnedBadge.awarded_at.desc(),EarnedBadge.badge_id)))
    xp=sum(x.xp for x in earned)
    owned={x.badge_id for x in earned}
    history=[dict(**decorate(x.snapshot),at=x.awarded_at,manual=bool(x.issued_by)) for x in earned]
    pending=[]
    pref=None
    if eid==mine:
        pref=db.get(EmployeeNotificationPreference,(eid,'achievement'))
        values=s.progress.get('people',{}).get(str(eid),{})
        today=day()
        for b in db.scalars(select(Badge).order_by(Badge.id)):
            c=b.config
            if b.id in owned or not svc.active(c,today):continue
            if c['secret']:pending.append({'secret':True});continue
            value=values.get(c['rule'],'0') if s.updated and c['rule']!='manual' else None
            pending.append(dict(**decorate(c),value=value,unit=svc.RULES[c['rule']]))
    return dict(enabled=True,name=db.get(Employee,eid).full_name,own=eid==mine,xp=xp,level=level(xp),history=history,pending=pending,
                updated=s.updated,stale=bool(s.error),notifications=s.notify and eid==mine,
                subscribed=not pref or pref.enabled)


@router.put('/subscribe')
def subscribe(on:bool,user=Depends(get_current_user),db=Depends(get_db)):
    require_access(db,user,'badges.view')
    e=current_employee(db,user)
    if not e:raise HTTPException(404,'Нет сотрудника')
    db.merge(EmployeeNotificationPreference(employee_id=e.id,event_type='achievement',enabled=on))
    db.commit()
    return {'ok':True}


@router.get('/manual')
def options(user=Depends(get_current_user),db=Depends(get_db)):
    enabled(db)
    _,people=allowed(db,user,True)
    return dict(people=[dict(id=e,name=n) for e,n in people.items()],
                badges=[dict(id=b.id,name=b.config['name'],xp=b.config['xp'],revision=b.revision)
                for b in db.scalars(select(Badge).order_by(Badge.id))
                if b.config['rule']=='manual' and svc.active(b.config,day())])


@router.post('/manual')
def issue(employee_id:int,badge_id:int,revision:int,user=Depends(get_current_user),db=Depends(get_db)):
    s=svc.locked(db)
    if not s.enabled:raise HTTPException(404,'Достижения отключены')
    if employee_id not in allowed(db,user,True)[1]:raise HTTPException(403,'Нет доступа к сотруднику')
    b=db.get(Badge,badge_id)
    if not b or b.revision!=revision or b.config['rule']!='manual' or not svc.active(b.config,day()):
        raise HTTPException(409,'Проверьте условия награды')
    if db.get(EarnedBadge,(employee_id,badge_id)):raise HTTPException(409,'Награда уже выдана')
    svc.grant(db,employee_id,b,s.notify,user.id)
    audit(db,user,'badges.issue','employee',employee_id,{'badge':badge_id,'xp':b.config['xp']})
    db.commit()
    return {'ok':True}

@router.get('/contests')
def contests(month:date|None=None,user=Depends(get_current_user),db=Depends(get_db)):
    from app.api.ranking import rank
    Link=CoreDirectoryLink
    require_access(db,user,'badges.view')
    s=enabled(db)
    settings=db.get(AppSetting,'module_states')
    modules=settings.value_json if settings else {}
    if not modules.get('ratings') or not has_access(db,user,'ranking.view'):
        raise HTTPException(403,'Нет доступа к рейтингу магазинов')
    scopes={require_access(db,user,k)['data_scope'] for k in ('badges.view','ranking.view')}
    q=select(Store.id,Store.name,Link.saby_id).join(Link,(Link.kind=='store')&(Link.store_id==Store.id)).where(Store.active.is_(True))
    if scopes!={'network'}:
        ids=set(assigned_store_ids(db,user))
        if 'own' in scopes:
            me=current_employee(db,user)
            ids &= {me.primary_store_id} if me else set()
        q=q.where(Store.id.in_(ids))
    stores=db.execute(q.order_by(Store.name)).all()
    data=s.progress.get('contests',{})
    months=sorted((m for m,v in data.items() if any(r.saby_id in v for r in stores)),reverse=True)
    current=day().replace(day=1)
    month=month or current
    points=data.get(str(month),{})
    plan_ids=targets.visible(db,user) if modules.get('plans') and has_access(db,user,'targets.view') else set()
    plans=dict(db.execute(select(TargetMonth.store_id,TargetMonth.amount).where(
        TargetMonth.month==month,TargetMonth.store_id.in_([r.id for r in stores if plan_ids is None or r.id in plan_ids]))).all())
    rows=[]
    for r in stores:
        if r.saby_id not in points:continue
        amount,n=points[r.saby_id]
        plan=plans.get(r.id)
        rows.append(dict(name=r.name,revenue=amount,checks=n,average=str((Decimal(amount)/n).quantize(Decimal('0.01'),rounding='ROUND_HALF_UP')),
            percent=targets.progress(plan,Decimal(amount),0)['percent'] if plan else None))
    return dict(month=month,months=sorted(set(months+[str(current),str(month)]),reverse=True),
                current=month==current,rows=rank(rows,('revenue','checks','average','percent')))
