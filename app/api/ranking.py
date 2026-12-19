"""Sales rankings within the user's permitted stores."""
from collections import defaultdict
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.api import metrics, targets
from app.core.permissions import (assigned_store_ids, current_employee,
                                  has_access, module_guard, require_access)
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import AppSetting, CoreDirectoryLink as Link, Employee, Store, TargetMonth

router=APIRouter(prefix="/api/ratings", dependencies=[Depends(module_guard("ratings"))])
Period=Literal["month","previous_month","week","today","yesterday"]


def rank(rows, fields):
    """Equal displayed results share a place; missing results have no place."""
    for field in fields:
        values=sorted({Decimal(r[field]) for r in rows if r.get(field) is not None}, reverse=True)
        places={value:i+1 for i,value in enumerate(values)}
        for r in rows:
            r.setdefault("places",{})[field]=places.get(Decimal(r[field])) if r.get(field) is not None else None
    return rows


def amounts(rows):
    t=metrics.totals(rows)
    return {k:t[k] if t else None for k in ("revenue","average","checks")}


def shops(stores, plans, data):
    grouped=defaultdict(list)
    for r in data.rows:
        grouped[r.point].append(r)
    results=[]
    for store in stores:
        rows=grouped[store.saby_id]
        plan=plans.get(store.id)
        percent=None
        if rows and plan:
            percent=targets.progress(plan,sum(r.revenue for r in rows),0)["percent"]
        results.append(dict(id=store.id,name=store.name,percent=percent,
                            linked=bool(store.saby_id),**amounts(rows)))
    return rank(results,("percent","revenue","average","checks"))


def sellers(rows, links, my_id):
    grouped=defaultdict(list)
    names={}
    omitted=0
    for row in rows:
        link=links.get(row.seller)
        if not link:
            omitted+=row.checks
            continue
        grouped[link.employee_id].append(row)
        names[link.employee_id]=link.full_name
    result=[]
    for employee, group in grouped.items():
        if not any(r.checks for r in group):
            continue
        words=names[employee].split()
        display=" ".join(words[:1]+[w[0]+"." for w in words[1:]])
        result.append(dict(name=display or "Сотрудник",mine=employee==my_id,**amounts(group)))
    return dict(rows=rank(result,("revenue","average","checks")),omitted=omitted)


@router.get("/sales")
def sales(response:Response,period:Period="month",refresh:bool=False,
          user=Depends(get_current_user),db=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    scope=require_access(db,user,"ranking.view")["data_scope"]
    me=current_employee(db,user)
    my_id=me.id if me else None
    q=select(Store.id,Store.name,Link.saby_id).outerjoin(
        Link,(Link.kind=="store")&(Link.store_id==Store.id)).where(Store.active.is_(True))
    if scope!="network":
        ids=set(assigned_store_ids(db,user))
        if scope=="own":
            ids &= {me.primary_store_id} if me else set()
        q=q.where(Store.id.in_(ids))
    stores=db.execute(q.order_by(Store.name)).all()
    if not stores:
        return {"stores":[]}
    settings=db.get(AppSetting,"module_states")
    show_plan=bool(period in ("month","previous_month") and settings and
                   (settings.value_json or {}).get("plans") and has_access(db,user,"targets.view"))
    plan_ids=targets.visible(db,user) if show_plan else set()
    links={r.saby_id:r for r in db.execute(select(Link.saby_id,Link.employee_id,Employee.full_name)
           .join(Employee,Employee.id==Link.employee_id).where(Link.kind=="seller",Link.shared.is_(False)))}
    db.rollback()
    data=metrics.fetch_report(period,refresh)
    plans={}
    if show_plan:
        allowed=[s.id for s in stores if plan_ids is None or s.id in plan_ids]
        plans=dict(db.execute(select(TargetMonth.store_id,TargetMonth.amount).where(
            TargetMonth.month==data.start,TargetMonth.store_id.in_(allowed))).all())
    points={s.saby_id:s.id for s in stores if s.saby_id}
    visible=[r for r in data.rows if r.point in points]
    per_store=defaultdict(list)
    for r in visible:
        per_store[points[r.point]].append(r)
    return dict(start=data.start,end=data.end,generated=data.generated,last_sync=data.last_sync,
                stores=shops(stores,plans,data),plan_enabled=show_plan,
                all_staff=sellers(visible,links,my_id),
                staff={s.id:sellers(per_store[s.id],links,my_id) for s in stores},
                fallback=sum(r.fallback for r in visible))
