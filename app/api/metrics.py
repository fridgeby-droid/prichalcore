"""Read-only admin sales report from Prichal AI."""
import os
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field, StrictInt
from sqlalchemy import select

from app.api.admin_center import admin_only
from app.db.database import get_db
from app.db.models import CoreDirectoryLink as Link, Store, Employee

router = APIRouter(prefix="/api/admin-center")
Period = Literal["today", "yesterday", "week", "month", "previous_month"]
ID = Annotated[str, Field(pattern=r"^[0-9]{1,20}$")]
Count = Annotated[StrictInt, Field(ge=0)]
Money = Annotated[Decimal, Field(ge=0, max_digits=28, decimal_places=4)]


class Point(BaseModel):
    point: ID
    name: str


class PaymentGroup(BaseModel):
    point: ID
    seller: ID | None
    label: str | None
    checks: Count
    return_checks: Count
    fallback: Count
    revenue: Money
    returns: Money


class Snapshot(BaseModel):
    version: Literal[1]
    period: Period
    start: date
    end: date
    hour: int = Field(ge=0, le=23)
    timezone: str
    generated: AwareDatetime
    last_sync: AwareDatetime | None
    stores: list[Point]
    rows: list[PaymentGroup]


def connection():
    base = (os.getenv("PRICHAL_AI_URL") or os.getenv("AI_AGENT_URL") or "https://prichal-ai.bothost.tech").strip().rstrip("/")
    key = os.getenv("CORE_METRICS_API_KEY", "").strip()
    url = urlsplit(base)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment or len(key)<32:
        raise HTTPException(503, "Проверьте PRICHAL_AI_URL и CORE_METRICS_API_KEY в Core")
    return base, key


def fetch_report(period, refresh):
    base, key = connection()
    try:
        r = httpx.get(base + "/api/v1/core/metrics", params={"period":period,"refresh":refresh},
                      headers={"Authorization":"Bearer " + key}, timeout=12, follow_redirects=False)
        if r.status_code in (401,403,503):
            raise HTTPException(502, "Проверьте доступ к показателям и CORE_METRICS_API_KEY на обоих серверах")
        r.raise_for_status()
        data = Snapshot.model_validate_json(r.content)
        points = {s.point for s in data.stores}
        if data.period != period or data.end < data.start or len(points) != len(data.stores):
            raise ValueError
        seen = set()
        for row in data.rows:
            pair = row.point, row.seller
            if pair in seen or row.point not in points or not row.checks + row.return_checks:
                raise ValueError
            seen.add(pair)
        return data
    except httpx.HTTPError:
        raise HTTPException(502, "Не удалось получить показатели из Причал AI") from None
    except ValueError:
        raise HTTPException(502, "Некорректный отчёт Причал AI") from None


def totals(rows):
    if not rows:
        return None
    sales = sum(r.revenue for r in rows)
    checks = sum(r.checks for r in rows)
    return dict(revenue=f"{sales:.2f}", checks=checks,
                average=f"{sales/checks:.2f}" if checks else None,
                returns=f"{sum(r.returns for r in rows):.2f}",
                return_checks=sum(r.return_checks for r in rows),
                fallback=sum(r.fallback for r in rows))


def report(data, links):
    shops = defaultdict(list)
    for row in data.rows:
        shops[row.point].append(row)

    def sellers(rows):
        groups = defaultdict(list)
        for row in rows:
            link = links.get(("seller", row.seller))
            if link and link.employee_id and link.full_name and not link.shared:
                key = ("employee", str(link.employee_id), link.full_name)
            else:
                kind = "shared" if link and link.shared else "unlinked"
                key = (kind, row.seller, None)
            groups[key].append(row)
        return [dict(kind=kind, id=sid, name=name or next((x.label for x in group if x.label), "Без имени"),
                     totals=totals(group)) for (kind,sid,name), group in groups.items()]

    stores = []
    for s in data.stores:
        link = links.get(("store", s.point))
        name = link.store_name if link else None
        stores.append(dict(point=s.point, name=name or s.name, linked=bool(name),
                           totals=totals(shops[s.point]), sellers=sellers(shops[s.point])))
    return {**data.model_dump(exclude={"rows","stores"}), "stores":stores,
            "totals":totals(data.rows), "sellers":sellers(data.rows)}


@router.get("/metrics")
def metrics(response: Response, period: Period="today", refresh: bool=False,
            user=Depends(admin_only), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    rows = db.execute(select(Link.kind, Link.saby_id, Link.shared, Link.employee_id,
                             Store.name.label("store_name"), Employee.full_name)
                      .outerjoin(Store, Store.id==Link.store_id)
                      .outerjoin(Employee, Employee.id==Link.employee_id)).all()
    db.rollback()  # Release the read transaction before waiting on AI.
    return report(fetch_report(period, refresh), {(r.kind,r.saby_id):r for r in rows})
