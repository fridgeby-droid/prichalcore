"""Monthly targets live in Core. AI provides gross revenue only."""
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Annotated, Literal
from zoneinfo import ZoneInfo
import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api import metrics as m
from app.api.admin_center import audit
from app.core.permissions import assigned_store_ids, current_employee, effective_permission, require_access, module_guard
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import Store, TargetMonth, CoreDirectoryLink

router = APIRouter(prefix="/api/targets", dependencies=[Depends(module_guard("plans"))])
CENT = Decimal("0.01")


class Sale(BaseModel):
    point: m.ID
    revenue: m.Money
    fallback: m.Count


class Facts(BaseModel):
    version: Literal[1]
    month: date
    today: date
    generated: AwareDatetime
    last_sync: AwareDatetime | None
    sales: list[Sale]


class Change(BaseModel):
    store_id: int = Field(gt=0, strict=True)
    revision: m.Count
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None


class Batch(BaseModel):
    month: date
    changes: list[Change] = Field(min_length=1,max_length=500)


def check_month(month):
    if month.day!=1 or not 2020<=month.year<=2100:
        raise HTTPException(422,"Укажите первый день месяца")


def visible(db,user,edit=False):
    key = "targets.manage" if edit else "targets.view"
    perm = effective_permission(db,user,key)
    if edit and perm["access_level"]!="edit":
        return set()
    if not edit:
        require_access(db,user,key)
    if perm["data_scope"]=="network":
        return None
    ids=set(assigned_store_ids(db,user))
    if perm["data_scope"]=="own":
        e=current_employee(db,user)
        return ids & {e.primary_store_id} if e and not edit else set()
    return ids


def fetch(month,refresh):
    base,key=m.connection()
    params={"refresh":refresh}
    if month:
        params["month"]=month.isoformat()
    r=httpx.get(base+"/api/v1/core/targets",params=params,timeout=10,
                headers={"Authorization":"Bearer "+key},follow_redirects=False)
    r.raise_for_status()
    data=Facts.model_validate_json(r.content)
    if data.month!=(month or data.today.replace(day=1)) or len({s.point for s in data.sales})!=len(data.sales):
        raise ValueError
    return data


def money(value):
    return str(value.quantize(CENT,rounding=ROUND_HALF_UP)) if value is not None else None


def progress(plan,fact,days):
    result=dict(plan=money(plan),fact=money(fact),percent=None,remaining=None,daily=None,met=False)
    if plan and fact is not None:
        left=max(Decimal(0),plan-fact)
        result.update(percent=str((100*fact/plan).quantize(CENT,rounding=ROUND_HALF_UP)),
                      remaining=money(left),met=fact>=plan,
                      daily=str((left/days).quantize(CENT,rounding=ROUND_CEILING)) if days else None)
    return result


@router.get("")
def overview(response:Response, month:date|None=None, refresh:bool=False,
             user=Depends(get_current_user), db=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    if month:
        check_month(month)
    allowed=visible(db,user)
    editable=visible(db,user,True)
    q=select(Store.id, Store.name, CoreDirectoryLink.saby_id).outerjoin(
        CoreDirectoryLink,(CoreDirectoryLink.store_id==Store.id)&(CoreDirectoryLink.kind=="store")
    ).where(Store.active.is_(True)).order_by(Store.name)
    if allowed is not None:
        q=q.where(Store.id.in_(allowed))
    stores=db.execute(q).all()
    db.rollback()
    data=None
    try:
        if stores:
            data=fetch(month,refresh)
    except (httpx.HTTPError,ValueError,HTTPException):
        pass
    today=data.today if data else (datetime.now(ZoneInfo("Asia/Yekaterinburg"))-timedelta(hours=8)).date()
    month=month or today.replace(day=1)
    end=month.replace(day=monthrange(month.year,month.month)[1])
    days=max(0,(end-max(month,today)).days+1)
    rules={x.store_id:x for x in db.scalars(select(TargetMonth).where(
        TargetMonth.month==month,TargetMonth.store_id.in_([s.id for s in stores])))}
    sales={x.point:x for x in data.sales} if data else {}
    rows=[]
    plans=[]
    facts=[]
    for s in stores:
        rule=rules.get(s.id)
        plan=rule.amount if rule else None
        sale=sales.get(s.saby_id)
        fact=sale.revenue if sale else None
        if plan is not None:
            plans.append(plan)
        if fact is not None:
            facts.append(fact)
        reason=("Нет связи с Saby" if not s.saby_id else "Нет связи с AI" if not data else
                "Месяц ещё не начался" if month>today else "Нет данных о продажах" if not sale else None)
        rows.append(dict(id=s.id,name=s.name,editable=editable is None or s.id in editable,
                         revision=rule.revision if rule else 0,reason=reason,
                         fallback=sale.fallback if sale else 0,**progress(plan,fact,days)))
    total=progress(sum(plans) if plans and len(plans)==len(rows) else None,
                   sum(facts) if facts and len(facts)==len(rows) else None,days)
    return dict(month=month,today=today,days=days,rows=rows,total=total,planned=len(plans),
                plan_sum=money(sum(plans,Decimal(0))),reported=len(facts),
                fact_sum=money(sum(facts,Decimal(0))),available=data is not None,
                last_sync=data.last_sync if data else None)


@router.put("")
def save(payload:Batch,user=Depends(get_current_user),db=Depends(get_db)):
    check_month(payload.month)
    allowed=visible(db,user)
    editable=visible(db,user,True)
    ids={c.store_id for c in payload.changes}
    if len(ids)!=len(payload.changes):
        raise HTTPException(422,"Магазин указан дважды")
    if any(scope is not None and not ids<=scope for scope in (allowed,editable)):
        raise HTTPException(403,"Нет прав на изменение плана")
    locked=set(db.scalars(select(Store.id).where(Store.active.is_(True),Store.id.in_(ids))
                          .order_by(Store.id).with_for_update()))
    if locked!=ids:
        raise HTTPException(409,"Список магазинов изменился")
    rules={x.store_id:x for x in db.scalars(select(TargetMonth).where(
        TargetMonth.month==payload.month,TargetMonth.store_id.in_(ids)).with_for_update())}
    for c in payload.changes:
        r=rules.get(c.store_id)
        if c.revision!=(r.revision if r else 0):
            raise HTTPException(409,"План уже изменён. Обновите данные и проверьте суммы")
    for c in payload.changes:
        r=rules.get(c.store_id)
        if not r:
            r=TargetMonth(store_id=c.store_id,month=payload.month,revision=0)
            db.add(r)
        audit(db,user,"targets.save","store",c.store_id,dict(month=str(payload.month),
              before=money(r.amount),after=money(c.amount)))
        r.amount=c.amount
        r.updated_by=user.id
        r.revision+=1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Обновите данные и проверьте суммы") from None
    return {"ok":True,"saved":len(ids)}
