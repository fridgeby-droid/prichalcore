"""One permanent grant per employee and badge. Recalculation never rewrites grants."""
from collections import defaultdict
from datetime import date,datetime,timedelta
from decimal import Decimal
from html import escape
from typing import Literal
import httpx
from fastapi import HTTPException
from pydantic import BaseModel,AwareDatetime,Field
from sqlalchemy import select,func,text,distinct,update
from app.db import database
from app.db.models import (Badge, EarnedBadge, BadgeState, Employee, User, CoreDirectoryLink,
    TaskAssignee, TaskV2, TrainingAttempt, ShiftReport, EmployeeNotificationPreference)
from app.services.telegram import send_message

LEVELS=[(0,'Юнга'),(100,'Матрос'),(300,'Старший матрос'),(600,'Боцман'),(1000,'Штурман'),
        (1500,'Капитан'),(2500,'Адмирал'),(5000,'Легенда Причала')]
RULES={'manual':'Вручную','sales':'Личная выручка за всё время, ₽','monthly':'Лучший месяц, ₽',
       'best':'Лучшая смена, ₽','checks':'Чеки продаж','record':'Личные рекорды смены',
       'leader':'Победы по выручке за завершённый месяц','average':'Средний чек в % от сети за завершённый месяц',
       'shifts':'Завершённые смены AUTO','tasks':'Задачи в срок','handover':'Пересменки без замечаний',
       'tests':'Разные тесты на 100%','months':'Полные месяцы стажа'}
RARITIES=['Обычная','Редкая','Эпическая','Легендарная']
DEFAULTS=[
 ('Первый миллион','sales',1000000,200,1,'💰','Личная выручка за всё время'),
 ('Миллионер','monthly',1000000,500,2,'💎','Выручка за один месяц'),
 ('Горячая смена','best',100000,400,2,'🔥','Выручка за одну завершённую смену'),
 ('Лидер продаж','leader',1,600,3,'🏆','Первое место по личной выручке за завершённый месяц'),
 ('Тысячник','checks',1000,200,1,'🧾','Пробить тысячу чеков'),
 ('Личный рекорд','record',1,150,1,'🚀','Превзойти свой прошлый максимум смены на личной кассовой учётке'),
 ('Снайпер','average',120,400,2,'🎯','Средний чек за завершённый месяц на 20% выше среднего по сети'),
 ('Идеальный порядок','manual',1,200,1,'✨','Проверка на 100% · подтверждает руководитель'),
 ('Всё под контролем','tasks',30,250,1,'📋','Выполнить задачи до срока'),
 ('Надёжная смена','handover',20,250,1,'🤝','Сдать пересменки без замечаний'),
 ('Точность','manual',1,250,1,'📦','Месяц без пропуска обязательных заявок · подтверждает руководитель'),
 ('Знаток','tests',5,300,2,'📚','Сдать разные тесты на 100%'),
 ('Добро пожаловать на борт','shifts',1,100,0,'⚓','Первая завершённая смена'),
 ('Член экипажа','months',3,200,0,'⛵','Три месяца в команде'),
 ('Морской волк','months',12,500,2,'🌊','Год в команде'),
 ('Легенда Причала','months',36,1000,3,'👑','Три года в команде'),
 ('Наставник','manual',1,350,2,'🎓','Успешное обучение стажёра · подтверждает руководитель')]


def setup(conn):
    for table in (Badge,BadgeState,EarnedBadge):
        table.__table__.create(conn,checkfirst=True)
    if not conn.scalar(select(BadgeState.id)):
        conn.execute(BadgeState.__table__.insert().values(id=1,enabled=False,notify=True,progress={}))
        conn.execute(Badge.__table__.insert(),[dict(config=dict(name=n,rule=r,target=t,xp=x,
            rarity=RARITIES[q],icon=i,description=d,secret=r=='record',active=True,
            start=None,end=None,image=None),revision=1) for n,r,t,x,q,i,d in DEFAULTS])
    conn.execute(text("""
        INSERT INTO role_permissions(role_key,permission_key,access_level,data_scope,updated_at)
        SELECT key,'badges.view','view',CASE WHEN key IN ('seller','mentor','manager') THEN 'stores'
          ELSE 'network' END,CURRENT_TIMESTAMP FROM role_definitions
        WHERE key IN ('seller','mentor','manager','leader','operations_director','admin')
        ON CONFLICT(role_key,permission_key) DO NOTHING
    """))
    conn.execute(text("""
        INSERT INTO role_permissions(role_key,permission_key,access_level,data_scope,updated_at)
        SELECT key,'badges.grant','edit','network',CURRENT_TIMESTAMP FROM role_definitions
        WHERE key IN ('leader','operations_director','admin')
        ON CONFLICT(role_key,permission_key) DO NOTHING
    """))


class Sale(BaseModel):
    month: date
    seller: str|None
    point: str
    revenue: Decimal=Field(ge=0,allow_inf_nan=False)
    checks: int=Field(gt=0)


class Work(BaseModel):
    seller: str
    shifts: int=Field(ge=0)
    best: Decimal=Field(ge=0,allow_inf_nan=False)
    records: int=Field(ge=0)


class History(BaseModel):
    version: Literal[1]
    today: date
    generated: AwareDatetime
    sales: list[Sale]
    work: list[Work]


def fetch():
    from app.api.metrics import connection
    base,key=connection()
    response=httpx.get(base+'/api/v1/core/achievements',headers={'Authorization':'Bearer '+key},
                       timeout=40,follow_redirects=False)
    response.raise_for_status()
    data=History.model_validate_json(response.content)
    if len({(r.month,r.point,r.seller) for r in data.sales})!=len(data.sales) or any(
            r.month.day!=1 or r.month>data.today for r in data.sales) or len({w.seller for w in data.work})!=len(data.work):
        raise ValueError('Invalid snapshot')
    return data


def active(c,today):
    return c['active'] and (not c['start'] or c['start']<=str(today)) and (not c['end'] or c['end']>=str(today))


def grant(db,employee_id,badge,notify,issuer=None):
    db.add(EarnedBadge(employee_id=employee_id,badge_id=badge.id,snapshot=dict(badge.config),
           xp=badge.config['xp'],issued_by=issuer,notice='pending' if notify else 'silent'))


def calculate(db,h):
    employees=db.execute(select(Employee.id,Employee.hire_date).where(Employee.active.is_(True),
                       Employee.employment_status!='fired')).all()
    stats={e.id:defaultdict(int) for e in employees}
    links=dict(db.execute(select(CoreDirectoryLink.saby_id,CoreDirectoryLink.employee_id).where(
        CoreDirectoryLink.kind=='seller',CoreDirectoryLink.shared.is_(False),
        CoreDirectoryLink.employee_id.is_not(None))).all())
    for e in employees:
        if e.hire_date:
            d=e.hire_date
            stats[e.id]['months']=max(0,(h.today.year-d.year)*12+h.today.month-d.month-(h.today.day<d.day))
    for key,query in [
        ('tests',select(TrainingAttempt.employee_id,func.count(distinct(TrainingAttempt.test_id))).where(
            TrainingAttempt.passed.is_(True),TrainingAttempt.score_percent==100,
            TrainingAttempt.status=='submitted').group_by(TrainingAttempt.employee_id)),
        ('tasks',select(TaskAssignee.employee_id,func.count()).join(TaskV2,TaskV2.id==TaskAssignee.task_id).where(
            TaskAssignee.status=='done',TaskAssignee.completed_at<=TaskV2.deadline).group_by(TaskAssignee.employee_id)),
        ('handover',select(ShiftReport.employee_id,func.count()).where(
            ShiftReport.status=='accepted').group_by(ShiftReport.employee_id))]:
        for eid,n in db.execute(query):
            if eid in stats:stats[eid][key]=n
    for w in h.work:
        e=links.get(w.seller)
        if e in stats:
            stats[e]['best']=max(stats[e]['best'],w.best)
            stats[e]['shifts']+=w.shifts
            stats[e]['record']+=w.records
    monthly=defaultdict(lambda:defaultdict(lambda:[Decimal(0),0]))
    network=defaultdict(lambda:[Decimal(0),0])
    for sale in h.sales:
        e=links.get(sale.seller)
        network[sale.month][0]+=sale.revenue
        network[sale.month][1]+=sale.checks
        if e is None:continue
        row=monthly[sale.month][e]
        row[0]+=sale.revenue
        row[1]+=sale.checks
    for month,people in monthly.items():
        top=max(x[0] for x in people.values())
        gross,count=network[month]
        for e,(amount,n) in people.items():
            if e not in stats:continue
            v=stats[e]
            v['sales']+=amount
            v['checks']+=n
            v['monthly']=max(v['monthly'],amount)
            if month<h.today.replace(day=1) and gross:
                v['leader']+=int(top==amount and top>0)
                v['average']=max(v['average'],amount*count*100/(gross*n))
    return stats


def contest_data(h):
    months=defaultdict(lambda:defaultdict(lambda:[Decimal(0),0]))
    for sale in h.sales:
        item=months[str(sale.month)][sale.point]
        item[0]+=sale.revenue
        item[1]+=sale.checks
    return {k:{point:[str(a),n] for point,(a,n) in v.items()} for k,v in months.items()}


def locked(db):
    return db.scalar(select(BadgeState).where(BadgeState.id==1).with_for_update().execution_options(populate_existing=True))


def refresh(force=False):
    with database.session_scope() as db:
        s=locked(db)
        stamp=datetime.utcnow()
        if not s.enabled:return 0
        if s.attempted and stamp-s.attempted<timedelta(seconds=60 if force else 900):
            if force:raise HTTPException(409,'Расчёт уже запускался. Повторите через минуту')
            return 0
        s.attempted=stamp
    try:
        h=fetch()
        with database.session_scope() as db:
            s=locked(db)
            if not s.enabled or s.attempted!=stamp:return 0
            stats=calculate(db,h)
            awards=set(tuple(x) for x in db.execute(select(EarnedBadge.employee_id,EarnedBadge.badge_id)))
            rules=list(db.scalars(select(Badge)))
            new=0
            for e,values in stats.items():
                for badge in rules:
                    c=badge.config
                    if c['rule']=='manual' or not active(c,h.today) or (e,badge.id) in awards:continue
                    if values.get(c['rule'],0)>=Decimal(str(c['target'])):
                        grant(db,e,badge,s.notify and s.updated is not None)
                        new+=1
            s.progress=dict(today=str(h.today),people={str(k):{a:str(b) for a,b in v.items()} for k,v in stats.items()},
                            contests=contest_data(h))
            s.updated=datetime.utcnow()
            s.error=None
            return new
    except Exception:
        with database.session_scope() as db:
            s=locked(db)
            if s.attempted==stamp:s.error='Расчёт не завершён. Проверьте AI 0.3.64, ключ показателей и журнал Core.'
        raise


def deliver():
    with database.session_scope() as db:
        state=locked(db)
        if not state.enabled or not state.notify:return False
        first=db.scalar(select(EarnedBadge).where(EarnedBadge.notice=='pending').limit(1))
        if not first:return False
        e=db.get(Employee,first.employee_id)
        user=db.get(User,e.user_id) if e.user_id else None
        pref=db.get(EmployeeNotificationPreference,(e.id,'achievement'))
        rows=list(db.scalars(select(EarnedBadge).where(EarnedBadge.employee_id==e.id,EarnedBadge.notice=='pending').limit(10)))
        from app.core.permissions import has_access
        send=bool(user and user.active and user.status=='active' and user.telegram_id and user.telegram_id>0 and
                  e.active and e.employment_status!='fired' and (not pref or pref.enabled) and has_access(db,user,'badges.view'))
        for x in rows:x.notice='sending' if send else 'silent'
        if not send:return True
        chat=user.telegram_id
        ids=[(x.employee_id,x.badge_id) for x in rows]
        lines=[f"🏅 {escape(x.snapshot['name'])} · +{x.xp} XP" for x in rows]
    try:
        send_message(chat,'<b>Причал · Новые достижения</b>\n'+'\n'.join(lines)+'\n\nКоллекция — на личной странице.')
        result='sent'
    except Exception:
        result='failed'
    with database.session_scope() as db:
        for key in ids:
            item=db.get(EarnedBadge,key)
            if item:item.notice=result
    return True


def tick():
    import threading
    import logging
    if not _running.acquire(False):return
    def work():
        try:
            try:refresh()
            except Exception:logging.getLogger(__name__).error("Achievement refresh failed")
            for _ in range(20):
                if not deliver():break
        except Exception:
            logging.getLogger(__name__).error("Achievement delivery failed")
        finally:_running.release()
    threading.Thread(target=work,daemon=True,name='core-achievements').start()


from threading import Lock
_running=Lock()
