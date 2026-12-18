from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote
from io import BytesIO, StringIO
import csv

import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from app.core.config import PHOTO_REQUEST_TTL_MINUTES
from app.core.security import get_current_user
from app.core.permissions import require_access, require_any_access, assigned_store_ids, assert_store_scope
from app.core.serializers import row
from app.db.database import get_db
from app.db.models import (
    Category,
    OrderScheduleRule,
    PriceList,
    PriceListUploadRequest,
    Product,
    ProductOrderLimit,
    Store,
    StoreProduct,
    Supplier,
    UnitOfMeasure,
)
from app.services.telegram import file_download_url, get_file_path, send_message

router = APIRouter(prefix="/api/order-settings", tags=["order-settings"])


def _commit_or_conflict(db: Session, message: str = "Объект используется и не может быть удалён"):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, message)


def _reference_access(db: Session, user):
    return require_any_access(db,user,("orders.list","orders.create","orders.schedule_view","orders.stores_create","orders.stores_edit","orders.suppliers_create","orders.suppliers_edit","orders.products_create","orders.products_edit","orders.categories_manage","orders.units_manage","orders.limits_manage","orders.prices_manage","orders.import"),"view")



class StoreIn(BaseModel):
    name: str
    code: str | None = None


@router.get("/stores")
def stores(user=Depends(get_current_user), db: Session = Depends(get_db)):
    p=_reference_access(db,user);q=select(Store)
    if p["data_scope"]!="network":q=q.where(Store.id.in_(assigned_store_ids(db,user) or [-1]))
    return [row(x,"id","name","code","active") for x in db.scalars(q.order_by(Store.name)).all()]


@router.post("/stores")
def create_store(payload: StoreIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.stores_create","edit")
    obj = Store(name=payload.name.strip(), code=(payload.code or None))
    db.add(obj); _commit_or_conflict(db, "Магазин с таким названием/кодом уже существует"); db.refresh(obj)
    return row(obj, "id", "name", "code", "active")


@router.patch("/stores/{store_id}")
def update_store(store_id: int, payload: dict[str, Any], user=Depends(get_current_user), db: Session = Depends(get_db)):
    if "active" in payload:require_access(db,user,"orders.stores_disable","edit")
    if any(k in payload for k in ("name","code")):require_access(db,user,"orders.stores_edit","edit")
    obj = db.get(Store, store_id)
    if not obj: raise HTTPException(404, "Магазин не найден")
    for k in ("name", "code", "active"):
        if k in payload: setattr(obj, k, payload[k])
    _commit_or_conflict(db, "Не удалось изменить магазин")
    return row(obj, "id", "name", "code", "active")


@router.delete("/stores/{store_id}")
def delete_store(store_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.stores_delete","edit")
    obj = db.get(Store, store_id)
    if not obj: raise HTTPException(404, "Магазин не найден")
    db.delete(obj); _commit_or_conflict(db, "Магазин уже используется. Отключите его вместо удаления.")
    return {"ok": True}


class SupplierIn(BaseModel):
    name: str
    deadline_time: str = "10:00"


@router.get("/suppliers")
def suppliers(user=Depends(get_current_user), db: Session = Depends(get_db)):
    _reference_access(db,user)
    return [row(x, "id", "name", "deadline_time", "active", "saby_transfer") for x in db.scalars(select(Supplier).order_by(Supplier.name)).all()]


@router.post("/suppliers")
def create_supplier(payload: SupplierIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.suppliers_create","edit")
    obj = Supplier(name=payload.name.strip(), deadline_time=payload.deadline_time)
    db.add(obj); _commit_or_conflict(db, "Поставщик с таким названием уже существует"); db.refresh(obj)
    return row(obj, "id", "name", "deadline_time", "active", "saby_transfer")


@router.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, payload: dict[str, Any], user=Depends(get_current_user), db: Session = Depends(get_db)):
    if "active" in payload:require_access(db,user,"orders.suppliers_disable","edit")
    if any(k in payload for k in ("name","deadline_time")):require_access(db,user,"orders.suppliers_edit","edit")
    obj = db.get(Supplier, supplier_id)
    if not obj: raise HTTPException(404, "Поставщик не найден")
    if "saby_transfer" in payload:
        require_access(db,user,"orders.suppliers_edit","edit")
        require_access(db,user,"orders.transfer","edit")
        if type(payload["saby_transfer"]) is not bool:raise HTTPException(422,"Укажите да или нет")
    for k in ("name", "deadline_time", "active", "saby_transfer"):
        if k in payload: setattr(obj, k, payload[k])
    _commit_or_conflict(db, "Не удалось изменить поставщика")
    return row(obj, "id", "name", "deadline_time", "active", "saby_transfer")


@router.delete("/suppliers/{supplier_id}")
def delete_supplier(supplier_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.suppliers_delete","edit")
    obj = db.get(Supplier, supplier_id)
    if not obj: raise HTTPException(404, "Поставщик не найден")
    db.delete(obj); _commit_or_conflict(db, "Поставщик уже используется. Отключите его вместо удаления.")
    return {"ok": True}


class CategoryIn(BaseModel):
    name: str
    supplier_id: int | None = None


@router.get("/categories")
def categories(user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_any_access(db,user,("orders.categories_manage","orders.create","orders.list"),"view")
    return [row(x, "id", "name", "supplier_id", "active") for x in db.scalars(select(Category).order_by(Category.name)).all()]


@router.post("/categories")
def create_category(payload: CategoryIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.categories_manage","edit")
    obj = Category(name=payload.name.strip(), supplier_id=payload.supplier_id)
    db.add(obj); _commit_or_conflict(db, "Такая категория уже существует"); db.refresh(obj)
    return row(obj, "id", "name", "supplier_id", "active")


@router.patch("/categories/{category_id}")
def update_category(category_id: int, payload: dict[str, Any], user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.categories_manage","edit")
    obj = db.get(Category, category_id)
    if not obj: raise HTTPException(404, "Категория не найдена")
    for k in ("name", "supplier_id", "active"):
        if k in payload: setattr(obj, k, payload[k])
    _commit_or_conflict(db, "Не удалось изменить категорию")
    return row(obj, "id", "name", "supplier_id", "active")


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.categories_manage","edit")
    obj = db.get(Category, category_id)
    if not obj: raise HTTPException(404, "Категория не найдена")
    db.delete(obj); _commit_or_conflict(db, "Категория используется товарами. Отключите её вместо удаления.")
    return {"ok": True}


class UnitIn(BaseModel):
    name: str
    short_name: str


@router.get("/units")
def units(user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_any_access(db,user,("orders.units_manage","orders.create","orders.list"),"view")
    return [row(x, "id", "name", "short_name", "active") for x in db.scalars(select(UnitOfMeasure).order_by(UnitOfMeasure.name)).all()]


@router.post("/units")
def create_unit(payload: UnitIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.units_manage","edit")
    obj = UnitOfMeasure(name=payload.name.strip(), short_name=payload.short_name.strip())
    db.add(obj); _commit_or_conflict(db, "Такая единица измерения уже существует"); db.refresh(obj)
    return row(obj, "id", "name", "short_name", "active")


@router.patch("/units/{unit_id}")
def update_unit(unit_id: int, payload: dict[str, Any], user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.units_manage","edit")
    obj = db.get(UnitOfMeasure, unit_id)
    if not obj: raise HTTPException(404, "Единица измерения не найдена")
    for k in ("name", "short_name", "active"):
        if k in payload: setattr(obj, k, payload[k])
    _commit_or_conflict(db, "Не удалось изменить единицу измерения")
    return row(obj, "id", "name", "short_name", "active")


@router.delete("/units/{unit_id}")
def delete_unit(unit_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.units_manage","edit")
    obj = db.get(UnitOfMeasure, unit_id)
    if not obj: raise HTTPException(404, "Единица измерения не найдена")
    db.delete(obj); _commit_or_conflict(db)
    return {"ok": True}


class ProductIn(BaseModel):
    name: str
    supplier_id: int
    category_id: int | None = None
    unit: str = "шт"


@router.get("/products")
def products(user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_any_access(db,user,("orders.products_create","orders.products_edit","orders.products_disable","orders.products_delete","orders.import","orders.create","orders.list"),"view")
    from app.db.models import ImportedPriceItem
    imported={i.product_id:i for i in db.scalars(select(ImportedPriceItem))}
    limits={l.product_id:l for l in db.scalars(select(ProductOrderLimit).where(ProductOrderLimit.store_id.is_(None),ProductOrderLimit.active.is_(True)))}
    result=[]
    for p in db.scalars(select(Product).order_by(Product.name)):
        item=imported.get(p.id);lim=limits.get(p.id)
        step=item.step if item else lim.step_qty if lim else None
        result.append({**row(p,"id","name","supplier_id","category_id","unit","active"),"imported":bool(item),"step_qty":str(step) if step else None,"step_confirmed":bool(item and item.confirmed_unit==p.unit),"source_name":item.source_name if item else None,"source_unit":item.source_unit if item else None,"overrides":item.overrides or {} if item else {}})
    return result


@router.post("/products")
def create_product(payload: ProductIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.products_create","edit")
    obj = Product(name=payload.name.strip(), supplier_id=payload.supplier_id, category_id=payload.category_id, unit=payload.unit.strip())
    db.add(obj); _commit_or_conflict(db, "Такой товар уже есть у поставщика"); db.refresh(obj)
    return row(obj, "id", "name", "supplier_id", "category_id", "unit", "active")


class BulkProductsIn(BaseModel):
    ids: list[int] = Field(min_length=1,max_length=500)
    changes: dict[str,Any]
    expected_units: dict[int,str] = Field(default_factory=dict)


@router.patch("/products/bulk")
def bulk_products(payload:BulkProductsIn,user=Depends(get_current_user),db:Session=Depends(get_db)):
    from app.db.models import ImportedPriceItem,ImportedPriceList
    from app.api.admin_center import audit
    changes=payload.changes
    if not changes or set(changes)-{'supplier_id','category_id','unit','step_qty','active'}:
        raise HTTPException(422,"Выберите поля для массового изменения")
    if set(changes)!={'active'}:require_access(db,user,'orders.products_edit','edit')
    if 'active' in changes:require_access(db,user,'orders.products_disable','edit')
    for key in ('supplier_id','category_id'):
        if key in changes and not (key=='category_id' and changes[key] is None):
            if type(changes[key]) is not int or changes[key]<=0:raise HTTPException(422,'Некорректный поставщик или категория')
    ids=sorted(set(payload.ids))
    catalogs=list(db.scalars(select(ImportedPriceItem.price_list_id).where(ImportedPriceItem.product_id.in_(ids)).distinct()))
    if catalogs:
        list(db.scalars(select(ImportedPriceList).where(ImportedPriceList.id.in_(catalogs)).order_by(ImportedPriceList.id).with_for_update()))
    products=list(db.scalars(select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update().execution_options(populate_existing=True)))
    if len(products)!=len(ids):raise HTTPException(409,'Список товаров изменился. Обновите справочник')
    for product in products:
        if 'unit' in changes and isinstance(changes['unit'],str) and changes['unit'].strip()!=product.unit and 'step_qty' not in changes:
            raise HTTPException(422,'При смене единицы укажите новый положительный шаг')
        if 'step_qty' in changes or 'unit' in changes:
            if payload.expected_units.get(product.id)!=product.unit:raise HTTPException(409,'Единицы товаров изменились. Обновите справочник и повторите выбор')
    bulk={
        'products':{p.id:p for p in products},
        'items':{i.product_id:i for i in db.scalars(select(ImportedPriceItem).where(ImportedPriceItem.product_id.in_(ids)).execution_options(populate_existing=True))},
        'suppliers':{x.id:x for x in db.scalars(select(Supplier))},
        'categories':{x.id:x for x in db.scalars(select(Category))},
        'limits':{x.product_id:x for x in db.scalars(select(ProductOrderLimit).where(ProductOrderLimit.product_id.in_(ids),ProductOrderLimit.store_id.is_(None)))},
    }
    updated=[]
    with db.no_autoflush:
        for product in products:
            patch=dict(changes)
            patch['expected_unit']=changes.get('unit',product.unit).strip() if isinstance(changes.get('unit',product.unit),str) else product.unit
            # Preserve permission semantics for active-only operations.
            if 'step_qty' not in changes:patch.pop('expected_unit',None)
            updated.append(_update_product(product.id,patch,user,db,commit=False,bulk=bulk))
    audit(db,user,'bulk_update','products',None,{'ids':ids,'fields':sorted(changes)})
    _commit_or_conflict(db,'Изменения не применены: конфликт товаров у поставщика')
    return {'ok':True,'count':len(ids),'products':updated}


@router.patch("/products/{product_id}")
def update_product(product_id: int, payload: dict[str, Any], user=Depends(get_current_user), db: Session = Depends(get_db)):
    return _update_product(product_id,payload,user,db)


def _update_product(product_id, payload, user, db, commit=True, bulk=None):
    from decimal import Decimal, InvalidOperation
    from app.db.models import ImportedPriceItem, ImportedPriceList
    if set(payload)!={"active"}:require_access(db,user,"orders.products_edit","edit")
    if "active" in payload:require_access(db,user,"orders.products_disable","edit")
    item=bulk["items"].get(product_id) if bulk is not None else db.scalar(select(ImportedPriceItem).where(ImportedPriceItem.product_id==product_id))
    if item and bulk is None:
        db.scalar(select(ImportedPriceList).where(ImportedPriceList.id==item.price_list_id).with_for_update())
        db.refresh(item)
    obj=bulk["products"].get(product_id) if bulk is not None else db.scalar(select(Product).where(Product.id==product_id).with_for_update().execution_options(populate_existing=True))
    if not obj:raise HTTPException(404,"Товар не найден")
    overrides=dict(item.overrides or {}) if item else {}
    if item and "supplier_id" in payload and payload['supplier_id']!=obj.supplier_id:
        raise HTTPException(400,"Поставщик импортированных товаров назначается всему прайсу")
    reset=payload.get('reset_source',[])
    if not isinstance(reset,list) or any(k not in {'name','unit'} for k in reset):raise HTTPException(422,"Неверные поля Saby")
    old_unit=obj.unit
    for key in ('name','unit'):
        if key in reset:
            value=getattr(item,'source_'+key,None) if item else None
            if not value:raise HTTPException(409,"Значение источника ещё не загружено")
            setattr(obj,key,value);overrides.pop(key,None)
        elif key in payload:
            value=payload[key]
            if not isinstance(value,str) or not value.strip() or len(value.strip())>(64 if key=='unit' else 240):raise HTTPException(422,"Проверьте название и единицу измерения")
            if value.strip()!=getattr(obj,key) and item:overrides[key]=True
            setattr(obj,key,value.strip())
    for key,model in [('supplier_id',Supplier),('category_id',Category)]:
        if key in payload:
            value=payload[key]
            ref=bulk["suppliers" if key=="supplier_id" else "categories"].get(value) if bulk is not None else db.get(model,value) if value is not None else None
            if (value is None and key=='supplier_id') or (value is not None and not ref):raise HTTPException(400,"Не найден поставщик или категория")
            setattr(obj,key,value)
    if obj.category_id:
        cat=bulk["categories"].get(obj.category_id) if bulk is not None else db.get(Category,obj.category_id)
        if cat.supplier_id and cat.supplier_id!=obj.supplier_id:raise HTTPException(400,"Категория другого поставщика")
    if item and old_unit!=obj.unit:item.confirmed_unit=None
    if 'step_qty' in payload:
        try:
            step=Decimal(str(payload['step_qty']))
            if not step.is_finite() or step<=0 or step>=Decimal('1000000000000') or step.as_tuple().exponent < -6:raise ValueError()
        except (InvalidOperation,ValueError):raise HTTPException(422,"Шаг должен быть положительным, до 6 знаков после запятой")
        if item:
            if payload.get('expected_unit')!=obj.unit:raise HTTPException(409,"Единица изменилась. Проверьте и подтвердите шаг")
            item.step=step;item.confirmed_unit=obj.unit
        else:
            lim=bulk["limits"].get(product_id) if bulk is not None else db.scalar(select(ProductOrderLimit).where(ProductOrderLimit.product_id==product_id,ProductOrderLimit.store_id.is_(None)))
            if not lim:lim=ProductOrderLimit(product_id=product_id);db.add(lim)
            lim.step_qty=step;lim.active=True
    if 'active' in payload:
        if not isinstance(payload['active'],bool):raise HTTPException(422,"Некорректная активность")
        obj.active=payload['active']
        if item:overrides['disabled']=not payload['active']
    if item:
        item.overrides=overrides
        obj.active=bool(item.present and item.step and item.confirmed_unit==obj.unit and not overrides.get('disabled'))
    if commit:_commit_or_conflict(db,"Не удалось изменить товар")
    return row(obj,"id","name","supplier_id","category_id","unit","active")


@router.delete("/products/{product_id}")
def delete_product(product_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.products_delete","edit")
    from app.db.models import ImportedPriceItem
    if db.scalar(select(ImportedPriceItem.id).where(ImportedPriceItem.product_id==product_id)):raise HTTPException(409,"Импортированный товар настраивается в разделе Прайсы Saby")
    obj = db.get(Product, product_id)
    if not obj: raise HTTPException(404, "Товар не найден")
    db.delete(obj); _commit_or_conflict(db, "Товар уже используется в заявках. Отключите его вместо удаления.")
    return {"ok": True}


class AssortmentIn(BaseModel):
    store_id:int
    product_id:int
    enabled:bool=True


@router.get("/assortment")
def assortment(store_id:int,user=Depends(get_current_user),db:Session=Depends(get_db)):
    p=require_any_access(db,user,("orders.products_edit","orders.create"),"view")
    if p["data_scope"]!="network" and store_id not in assigned_store_ids(db,user):raise HTTPException(403,"Нет доступа к магазину")
    mappings=list(db.scalars(select(StoreProduct).where(StoreProduct.store_id==store_id)).all())
    enabled={x.product_id for x in mappings if x.enabled}
    explicit=bool(mappings)
    products=list(db.scalars(select(Product).where(Product.active.is_(True)).order_by(Product.name)).all())
    return [{**row(p,"id","name","supplier_id","category_id","unit"),"enabled":(p.id in enabled if explicit else True)} for p in products]


@router.put("/assortment")
def save_assortment(payload:AssortmentIn,user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.products_edit","edit");assert_store_scope(db,user,"orders.products_edit",payload.store_id,minimum="edit",own_as_assigned=True)
    existing=list(db.scalars(select(StoreProduct).where(StoreProduct.store_id==payload.store_id)).all())
    if not existing:
        for pid in db.scalars(select(Product.id).where(Product.active.is_(True))).all():
            db.add(StoreProduct(store_id=payload.store_id,product_id=pid,enabled=True))
        db.flush()
    obj=db.get(StoreProduct,{"store_id":payload.store_id,"product_id":payload.product_id})
    if not obj:
        obj=StoreProduct(store_id=payload.store_id,product_id=payload.product_id,enabled=payload.enabled);db.add(obj)
    else:obj.enabled=payload.enabled
    db.commit();return {"ok":True}


class LimitIn(BaseModel):
    product_id: int
    store_id: int | None = None
    min_qty: float | None = None
    max_qty: float | None = None
    step_qty: float | None = None
    active: bool = True


@router.get("/limits")
def limits(user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.limits_manage","view")
    result=[]
    q=select(ProductOrderLimit, Product, Store).join(Product, Product.id==ProductOrderLimit.product_id).outerjoin(Store, Store.id==ProductOrderLimit.store_id).order_by(Product.name)
    for lim,p,s in db.execute(q).all():
        result.append({
            **row(lim,"id","product_id","store_id","active"),
            "product_name":p.name,"store_name":s.name if s else "Все магазины",
            "min_qty":float(lim.min_qty) if lim.min_qty is not None else None,
            "max_qty":float(lim.max_qty) if lim.max_qty is not None else None,
            "step_qty":float(lim.step_qty) if lim.step_qty is not None else None,
        })
    return result


@router.post("/limits")
def create_limit(payload: LimitIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.limits_manage","edit")
    if payload.store_id is not None:assert_store_scope(db,user,"orders.limits_manage",payload.store_id,minimum="edit",own_as_assigned=True)
    q=select(ProductOrderLimit).where(ProductOrderLimit.product_id==payload.product_id, ProductOrderLimit.store_id==payload.store_id)
    obj=db.scalar(q)
    if obj:
        for k,v in payload.model_dump().items(): setattr(obj,k,v)
    else:
        obj=ProductOrderLimit(**payload.model_dump());db.add(obj)
    _commit_or_conflict(db, "Не удалось сохранить лимит"); db.refresh(obj)
    return {"id":obj.id,"ok":True}


@router.patch("/limits/{limit_id}")
def update_limit(limit_id:int,payload:dict[str,Any],user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.limits_manage","edit")
    obj=db.get(ProductOrderLimit,limit_id)
    if not obj:raise HTTPException(404,"Лимит не найден")
    for k in ("product_id","store_id","min_qty","max_qty","step_qty","active"):
        if k in payload:setattr(obj,k,payload[k])
    _commit_or_conflict(db,"Не удалось изменить лимит")
    return {"ok":True}


@router.delete("/limits/{limit_id}")
def delete_limit(limit_id:int,user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.limits_manage","edit")
    obj=db.get(ProductOrderLimit,limit_id)
    if not obj:raise HTTPException(404,"Лимит не найден")
    db.delete(obj);db.commit();return {"ok":True}


class ScheduleIn(BaseModel):
    store_id:int
    supplier_id:int
    weekdays:list[int]


@router.get("/schedule")
def schedule(user=Depends(get_current_user),db:Session=Depends(get_db)):
    p=require_access(db,user,"orders.schedule_view","view");sq=select(Store);rq=select(OrderScheduleRule).where(OrderScheduleRule.active.is_(True),OrderScheduleRule.schedule_type=="order")
    if p["data_scope"]!="network":
        ids=assigned_store_ids(db,user);sq=sq.where(Store.id.in_(ids or [-1]));rq=rq.where(OrderScheduleRule.store_id.in_(ids or [-1]))
    stores=[row(x,"id","name","active") for x in db.scalars(sq.order_by(Store.name)).all()]
    suppliers=[row(x,"id","name","active") for x in db.scalars(select(Supplier).order_by(Supplier.name)).all()]
    rules=[row(x,"id","store_id","supplier_id","schedule_type","weekday","active") for x in db.scalars(rq.order_by(OrderScheduleRule.store_id,OrderScheduleRule.weekday)).all()]
    return {"stores":stores,"suppliers":suppliers,"rules":rules,"data_scope":p["data_scope"]}


@router.put("/schedule")
def save_schedule(payload:ScheduleIn,user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.schedule_edit","edit");assert_store_scope(db,user,"orders.schedule_edit",payload.store_id,minimum="edit",own_as_assigned=True)
    days=sorted({int(x) for x in payload.weekdays if 0<=int(x)<=6})
    db.execute(delete(OrderScheduleRule).where(OrderScheduleRule.store_id==payload.store_id,OrderScheduleRule.supplier_id==payload.supplier_id,OrderScheduleRule.schedule_type=="order"))
    for day in days:
        db.add(OrderScheduleRule(store_id=payload.store_id,supplier_id=payload.supplier_id,schedule_type="order",weekday=day,active=True))
    db.commit();return {"ok":True,"weekdays":days}



class BulkScheduleIn(BaseModel):
    supplier_id: int = Field(gt=0)
    store_ids: list[int] = Field(min_length=1, max_length=500)
    weekdays: list[int] = Field(min_length=1, max_length=7)


@router.put("/schedule/bulk")
def save_bulk_schedule(payload: BulkScheduleIn, user=Depends(get_current_user), db: Session=Depends(get_db)):
    require_access(db,user,"orders.schedule_edit","edit")
    ids=sorted(set(payload.store_ids)); days=sorted(set(payload.weekdays))
    if any(i<=0 for i in ids) or any(d<0 or d>6 for d in days):
        raise HTTPException(422,"Некорректные магазины или дни недели")
    for sid in ids:
        assert_store_scope(db,user,"orders.schedule_edit",sid,minimum="edit",own_as_assigned=True)
    supplier=db.get(Supplier,payload.supplier_id)
    if not supplier or not supplier.active:
        raise HTTPException(400,"Выберите активного поставщика")
    # Lock stores in deterministic order; validate the whole selection before changes.
    stores=list(db.scalars(select(Store).where(Store.id.in_(ids)).order_by(Store.id).with_for_update()).all())
    if len(stores)!=len(ids) or any(not s.active for s in stores):
        raise HTTPException(400,"Выберите существующие активные магазины")
    db.execute(delete(OrderScheduleRule).where(OrderScheduleRule.store_id.in_(ids),OrderScheduleRule.supplier_id==payload.supplier_id,OrderScheduleRule.schedule_type=="order"))
    db.add_all([OrderScheduleRule(store_id=sid,supplier_id=payload.supplier_id,schedule_type="order",weekday=day,active=True) for sid in ids for day in days])
    db.commit()
    return {"ok":True,"store_count":len(ids),"store_ids":ids,"weekdays":days}


def _norm_header(value: Any) -> str:
    return str(value or "").strip().lower().replace("ё", "е")


def _first_value(data: dict[str, Any], aliases: tuple[str, ...]):
    for alias in aliases:
        if alias in data and str(data[alias] or "").strip():
            return data[alias]
    return None


def _parse_product_rows(filename: str, content: bytes) -> list[dict[str, Any]]:
    lower = (filename or "").lower()
    rows: list[dict[str, Any]] = []
    if lower.endswith(".xlsx"):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise HTTPException(500, "На сервере не установлен openpyxl") from exc
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        values = list(ws.iter_rows(values_only=True))
        if not values:
            return []
        headers = [_norm_header(x) for x in values[0]]
        for vals in values[1:]:
            data = {headers[i]: vals[i] if i < len(vals) else None for i in range(len(headers)) if headers[i]}
            if any(v not in (None, "") for v in data.values()):
                rows.append(data)
        return rows
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = content.decode("cp1251")
        except UnicodeDecodeError as exc:
            raise HTTPException(400, "CSV должен быть в UTF-8 или Windows-1251") from exc
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if ";" in sample else ("\t" if "\t" in sample else ",")
    reader = csv.DictReader(StringIO(text), delimiter=delimiter)
    for raw in reader:
        data = {_norm_header(k): v for k, v in raw.items() if k is not None}
        if any(str(v or "").strip() for v in data.values()):
            rows.append(data)
    return rows


@router.get("/products/import-template")
def product_import_template(user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.import","view")
    content = "Товар;Поставщик;Категория;Единица\nПример товара;Пример поставщика;Пример категории;шт\n"
    return StreamingResponse(
        iter([content.encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=products_import_template.csv"},
    )


@router.post("/products/import")
async def import_products(file: UploadFile = File(...), user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_access(db,user,"orders.import","edit")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Файл пуст")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Файл больше 10 МБ")
    filename = file.filename or "products.csv"
    if not filename.lower().endswith((".csv", ".tsv", ".txt", ".xlsx")):
        raise HTTPException(400, "Поддерживаются XLSX, CSV и TSV")
    parsed = _parse_product_rows(filename, content)
    if not parsed:
        raise HTTPException(400, "В таблице нет строк с товарами")

    suppliers = list(db.scalars(select(Supplier)).all())
    supplier_map = {x.name.strip().lower(): x for x in suppliers}
    categories = list(db.scalars(select(Category)).all())
    category_map = {(x.supplier_id, x.name.strip().lower()): x for x in categories}
    units = list(db.scalars(select(UnitOfMeasure)).all())
    unit_map = {x.short_name.strip().lower(): x for x in units}
    unit_map.update({x.name.strip().lower(): x for x in units})
    products = list(db.scalars(select(Product)).all())
    product_map = {(x.supplier_id, x.name.strip().lower()): x for x in products}

    inserted = 0
    updated = 0
    errors: list[dict[str, Any]] = []
    for idx, data in enumerate(parsed, start=2):
        name = str(_first_value(data, ("товар", "название", "наименование", "product", "name")) or "").strip()
        supplier_name = str(_first_value(data, ("поставщик", "supplier")) or "").strip()
        category_name = str(_first_value(data, ("категория", "category")) or "").strip()
        unit_name = str(_first_value(data, ("единица", "ед. изм.", "ед изм", "единица измерения", "unit")) or "шт").strip()
        if not name or not supplier_name:
            errors.append({"row": idx, "error": "Нужны столбцы Товар и Поставщик"})
            continue
        supplier = supplier_map.get(supplier_name.lower())
        if not supplier:
            errors.append({"row": idx, "error": f"Поставщик «{supplier_name}» не найден"})
            continue

        category_id = None
        if category_name:
            ckey = (supplier.id, category_name.lower())
            category = category_map.get(ckey)
            if not category:
                category = Category(name=category_name, supplier_id=supplier.id, active=True)
                db.add(category)
                db.flush()
                category_map[ckey] = category
            category_id = category.id

        unit = unit_map.get(unit_name.lower())
        if not unit:
            unit = UnitOfMeasure(name=unit_name, short_name=unit_name, active=True)
            db.add(unit)
            db.flush()
            unit_map[unit_name.lower()] = unit

        pkey = (supplier.id, name.lower())
        product = product_map.get(pkey)
        if product:
            from app.db.models import ImportedPriceItem
            if db.scalar(select(ImportedPriceItem.id).where(ImportedPriceItem.product_id==product.id)):
                errors.append({"row":idx,"error":"Товар Saby: используйте редактор товара"});continue
            product.category_id = category_id
            product.unit = unit.short_name
            product.active = True
            updated += 1
        else:
            product = Product(name=name, supplier_id=supplier.id, category_id=category_id, unit=unit.short_name, active=True)
            db.add(product)
            db.flush()
            product_map[pkey] = product
            inserted += 1
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Импорт не завершён из-за дублирующихся данных") from exc
    return {"ok": True, "rows": len(parsed), "inserted": inserted, "updated": updated, "errors": errors[:100]}


class PriceListRequestIn(BaseModel):
    supplier_id:int
    title:str|None=None


@router.get("/price-lists")
def price_lists(user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.prices_manage","view")
    q=select(PriceList,Supplier).join(Supplier,Supplier.id==PriceList.supplier_id).where(PriceList.active.is_(True)).order_by(PriceList.created_at.desc())
    return [{**row(x,"id","supplier_id","title","file_name","mime_type","file_size","created_at"),"supplier_name":s.name} for x,s in db.execute(q).all()]


@router.post("/price-lists/request")
def request_price_list(payload:PriceListRequestIn,user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.prices_manage","edit")
    supplier=db.get(Supplier,payload.supplier_id)
    if not supplier:raise HTTPException(404,"Поставщик не найден")
    if not user.telegram_id: raise HTTPException(409,"Для отправки файла через бота нужен Telegram")
    for old in db.scalars(select(PriceListUploadRequest).where(PriceListUploadRequest.user_id==user.id,PriceListUploadRequest.status=="waiting")).all():old.status="cancelled"
    req=PriceListUploadRequest(user_id=user.id,supplier_id=payload.supplier_id,title=payload.title or f"Прайс-лист {supplier.name}",status="waiting",expires_at=datetime.utcnow()+timedelta(minutes=PHOTO_REQUEST_TTL_MINUTES))
    db.add(req);db.commit();db.refresh(req)
    send_message(user.telegram_id,f"📎 Отправьте <b>файлом</b> прайс-лист поставщика <b>{supplier.name}</b>.\nPDF, Excel или другой документ будет прикреплён к поставщику.")
    return {"id":req.id,"status":"waiting"}


@router.delete("/price-lists/{price_list_id}")
def delete_price_list(price_list_id:int,user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.prices_manage","edit")
    obj=db.get(PriceList,price_list_id)
    if not obj:raise HTTPException(404,"Прайс-лист не найден")
    db.delete(obj);db.commit();return {"ok":True}


@router.get("/price-lists/{price_list_id}/content")
def price_list_content(price_list_id:int,user=Depends(get_current_user),db:Session=Depends(get_db)):
    require_access(db,user,"orders.prices_manage","view")
    obj=db.get(PriceList,price_list_id)
    if not obj:raise HTTPException(404,"Прайс-лист не найден")
    path=get_file_path(obj.telegram_file_id)
    url=file_download_url(path)
    client=httpx.Client(timeout=60)
    response=client.stream("GET",url);response.__enter__()
    if response.status_code!=200:
        response.__exit__(None,None,None);client.close();raise HTTPException(502,"Не удалось получить файл из Telegram")
    ctype=response.headers.get("content-type",obj.mime_type or "application/octet-stream")
    filename=obj.file_name or "price-list"
    def gen():
        try:
            for chunk in response.iter_bytes():yield chunk
        finally:
            response.__exit__(None,None,None);client.close()
    return StreamingResponse(gen(),media_type=ctype,headers={"Content-Disposition":f"attachment; filename*=UTF-8\'\'{quote(filename)}"})
