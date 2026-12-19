from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select

from app.api import metrics as m
from app.core.permissions import assigned_store_ids, current_employee, require_access
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import CoreDirectoryLink as Link, Employee, EmployeeStore, Store

router = APIRouter(prefix="/api/performance")
Shift = Literal["DAY", "NIGHT"]


class Sales(BaseModel):
    day: date
    point: m.ID
    shift: Literal["DAY", "NIGHT", "UNKNOWN"]
    revenue: m.Money
    returns: m.Money
    checks: m.Count
    return_checks: m.Count
    fallback: m.Count


class Work(BaseModel):
    day: date
    point: m.ID
    store: str
    shift: Shift
    revenue: m.Money
    events: m.Count
    started_at: AwareDatetime
    ended_at: AwareDatetime
    status: str


class Detail(BaseModel):
    version: Literal[1]
    today: date
    shift: Shift
    timezone: str
    generated: AwareDatetime
    sellers: list[m.ID]
    points: list[m.ID] | None
    rows: list[Sales]
    shifts: list[Work]


def fetch(sellers, points, refresh):
    base, key = m.connection()
    try:
        r = httpx.post(base + "/api/v1/core/performance",
                       headers={"Authorization":"Bearer " + key},
                       json=dict(sellers=sorted(sellers), points=sorted(points) if points is not None else None,
                                 refresh=refresh), timeout=12, follow_redirects=False)
        r.raise_for_status()
        d = Detail.model_validate_json(r.content)
        if set(d.sellers)!=sellers or (None if d.points is None else set(d.points))!=points:
            raise ValueError
        if points is not None and any(x.point not in points for x in d.rows+d.shifts):
            raise ValueError
        if len({(x.point,x.day,x.shift) for x in d.rows})!=len(d.rows):
            raise ValueError
        return d
    except (ValueError,httpx.HTTPError):
        raise HTTPException(502,"Показатели недоступны. Проверьте обновление Причал AI и подключение.") from None


def summarize(d, stores):
    today = d.today
    first = today.replace(day=1)
    prev_end = first-timedelta(days=1)
    prev = prev_end.replace(day=1)
    days = min(today.day-1, prev_end.day)
    rows = [r for r in d.rows if first<=r.day<=today]
    current = [r for r in rows if r.day==today and r.shift==d.shift]
    history = []
    counted = []
    for w in d.shifts:
        if not prev<=w.day<=today:
            continue
        active = w.day==today and w.shift==d.shift
        review = w.status!="AUTO"
        if not active and not review and w.day>=first:
            counted.append(w.revenue)
        history.append(dict(day=w.day, shift=w.shift, store=stores.get(w.point) or w.store,
                            revenue=f"{w.revenue:.2f}", events=w.events, active=active, review=review,
                            started=w.started_at, ended=w.ended_at))
    def comparison(start):
        selected = [r for r in d.rows if start<=r.day<start+timedelta(days=days)]
        return m.totals(selected)
    before, after = comparison(prev), comparison(first)
    change = None
    if before and after and Decimal(before["revenue"]):
        change = f"{(Decimal(after['revenue'])/Decimal(before['revenue'])-1)*100:.1f}"
    return dict(linked=True, today=today, generated=d.generated, timezone=d.timezone, shift=d.shift,
                month=m.totals(rows), current=m.totals(current), history=history,
                count=len(counted), per_shift=f"{sum(counted)/len(counted):.2f}" if counted else None,
                days=days, previous=before, comparable=after, change=change,
                daily=[dict(day=day, totals=m.totals([r for r in rows if r.day==day]))
                       for day in (first+timedelta(days=i) for i in range(today.day))])


def store_map(db, scope, user):
    q = select(Link.saby_id, Store.name).join(Store,Store.id==Link.store_id).where(Link.kind=="store")
    if scope=="stores":
        q = q.where(Store.active.is_(True), Store.id.in_(assigned_store_ids(db,user)))
    return dict(db.execute(q).all())


@router.get("/personal")
def personal(response: Response, employee_id: int|None=None, point: m.ID|None=None, refresh: bool=False,
             user=Depends(get_current_user), db=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    scope = require_access(db,user,"metrics.view")["data_scope"]
    me = current_employee(db,user)
    target = employee_id if employee_id is not None else (me.id if me else None)
    if scope=="own" and (not me or target!=me.id):
        raise HTTPException(403,"Доступны только собственные показатели")
    stores = store_map(db,scope,user)
    points = set(stores) if scope=="stores" else None
    if points==set():
        raise HTTPException(403,"Нет закреплённых магазинов со связью Saby")
    if point is not None:
        if scope=="own" or (points is not None and point not in points):
            raise HTTPException(403,"Нет доступа к магазину")
        points = {point}
    if scope=="stores" and employee_id is not None and (not me or target!=me.id):
        allowed = assigned_store_ids(db,user)
        if not db.scalar(select(EmployeeStore.store_id).where(
                EmployeeStore.employee_id==target, EmployeeStore.store_id.in_(allowed))):
            raise HTTPException(403,"Сотрудник не закреплён за вашими магазинами")
    sellers = set(db.scalars(select(Link.saby_id).where(
        Link.kind=="seller",Link.employee_id==target,Link.shared.is_(False)))) if target else set()
    if not sellers:
        return {"linked":False}
    db.rollback()
    return summarize(fetch(sellers,points,refresh),stores)


@router.get("/team")
def team(response: Response, period: m.Period="today", refresh: bool=False,
         user=Depends(get_current_user), db=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    scope = require_access(db,user,"metrics.view")["data_scope"]
    if scope=="own":
        raise HTTPException(403,"Доступны только собственные показатели")
    stores = store_map(db,scope,user)
    if scope=="stores" and not stores:
        raise HTTPException(403,"Нет закреплённых магазинов со связью Saby")
    rows = db.execute(select(Link.kind,Link.saby_id,Link.shared,Link.employee_id,
                             Store.name.label("store_name"),Employee.full_name)
                      .outerjoin(Store,Store.id==Link.store_id)
                      .outerjoin(Employee,Employee.id==Link.employee_id)).all()
    db.rollback()
    data = m.fetch_report(period,refresh)
    if scope=="stores":
        data = data.model_copy(update={"stores":[s for s in data.stores if s.point in stores],
                                       "rows":[r for r in data.rows if r.point in stores]})
    return m.report(data,{(r.kind,r.saby_id):r for r in rows})
