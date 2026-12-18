"""Separate web sessions. Telegram tokens cannot be exchanged here."""
from datetime import datetime, timedelta
import hashlib
import re
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.admin_center import admin_only, audit
from app.core.permissions import assigned_store_ids, role_key
from app.db.database import get_db
from app.db.models import Employee, Store, User, WebAccount, WebSession, WebThrottle

router = APIRouter()
admin = APIRouter(prefix="/api/admin-center/web")
DENIED = "Проверьте логин или телефон и пароль. При необходимости обратитесь к администратору."


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def phone(value):
    value = re.sub(r"[\s()-]", "", value or "")
    match = re.fullmatch(r"(?:(?:\+?7|8))?([0-9]{10})", value)
    return "+7" + match[1] if match else None


def phone_owner(db, number):
    if not number:
        return None
    ids = [eid for eid, value in db.execute(select(Employee.id, Employee.phone)
           .where(Employee.phone.is_not(None))) if phone(value) == number]
    return ids[0] if len(ids) == 1 else None


def derive(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000)
    return salt + ":" + key.hex()


def matches(password, stored):
    return secrets.compare_digest(derive(password, stored.split(":")[0]), stored)


def throttle(db, name, maximum):
    # Atomic counters shared by workers; do not use untrusted forwarded headers.
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    now = datetime.utcnow()
    db.execute(delete(WebThrottle).where(WebThrottle.until <= now))
    stmt = insert(WebThrottle).values(key=digest(name), attempts=1, until=now+timedelta(minutes=10))
    n = db.scalar(stmt.on_conflict_do_update(index_elements=["key"],
                  set_={"attempts": WebThrottle.attempts+1}).returning(WebThrottle.attempts))
    db.commit()
    if n > maximum:
        raise HTTPException(429, "Слишком много попыток. Попробуйте через 10 минут.")


async def fields(request: Request):
    # Do not echo invalid password inputs in FastAPI 422 responses.
    try:
        data = await request.json()
        if isinstance(data, dict) and all(isinstance(v, str) and len(v)<=256 and v.isprintable()
                                         for v in data.values()):
            return data
    except (ValueError, UnicodeError):
        pass
    raise HTTPException(400, "Проверьте введённые данные")


def eligible(e, u):
    return e and u and u.active and u.status == "active" and e.active and e.employment_status != "fired" and e.user_id == u.id


def revoke(db, uid):
    db.execute(delete(WebSession).where(WebSession.user_id == uid))


def disable(db, eid):
    account = db.scalar(select(WebAccount).where(WebAccount.employee_id == eid).with_for_update())
    if account:
        revoke(db, account.user_id)
        db.delete(account)


@admin.post("/{eid}/{action}")
def manage(eid: int, action: str, data=Depends(fields), actor=Depends(admin_only), db=Depends(get_db)):
    e = db.scalar(select(Employee).where(Employee.id == eid).with_for_update())
    if not e:
        raise HTTPException(404, "Сотрудник не найден")
    account = db.scalar(select(WebAccount).where(WebAccount.employee_id == eid).with_for_update())
    if action == "info":
        return {"login": account.login if account else "", "phone_ready": phone_owner(db, phone(e.phone)) == eid,
                "user_id": e.user_id}
    if action == "issue":
        if e.user_id is None and data.get("user_id") == "" and data.get("role"):
            if e.telegram_id or account or not e.active or e.employment_status=="fired":
                raise HTTPException(409, "Проверьте статус сотрудника и привязку Telegram")
            if db.get_bind().dialect.name=="sqlite":
                from sqlalchemy import inspect
                if any(c["name"]=="telegram_id" and not c["nullable"] for c in inspect(db.connection()).get_columns("users")):
                    raise HTTPException(409, "Для входа без Telegram обновите старую схему SQLite: users.telegram_id должен допускать NULL")
            from app.services.user_approval import approve_user
            user = User(full_name=e.full_name, telegram_id=None)
            db.add(user)
            db.flush()
            e.user_id = user.id
            approve_user(db, actor, user.id, data["role"], employee=e)
            db.flush()
            data["user_id"] = str(user.id)
        if str(e.user_id) != data.get("user_id") or not e.user_id or not eligible(e, db.get(User, e.user_id)):
            raise HTTPException(409, "Сохраните связь с активным пользователем Core и заново откройте карточку")
        login = data.get("login","").strip().lower()
        if not re.fullmatch("[a-zа-яё][a-zа-яё0-9._-]{2,47}", login):
            raise HTTPException(400, "Логин: 3–48 символов, первая буква, далее буквы, цифры, точка, дефис или _")
        if account and account.user_id != e.user_id:
            raise HTTPException(409, "Сначала отключите прежний веб-доступ")
        if not account:
            account = WebAccount(user_id=e.user_id, employee_id=e.id)
            db.add(account)
        temporary = secrets.token_urlsafe(15)
        account.password_hash = derive(temporary)
        account.login = login
        account.temporary_until = datetime.utcnow()+timedelta(hours=24)
        revoke(db, e.user_id)
        result = {"user_id":e.user_id, "temporary":temporary, "login":login}
    elif action in ("revoke","disable") and account:
        revoke(db, account.user_id)
        if action == "disable":
            db.delete(account)
        result = {"ok":True}
    else:
        raise HTTPException(404, "Веб-доступ не настроен")
    audit(db, actor, "web."+action, "employee", eid)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Логин или учётная запись уже используются")
    return result


def credentials(db, uid):
    return db.execute(select(WebAccount, Employee, User)
        .join(Employee, Employee.id == WebAccount.employee_id)
        .join(User, User.id == WebAccount.user_id)
        .where(WebAccount.user_id == uid).with_for_update()).first()


COOKIE = "__Secure-prichal"
ORIGINS = {"https://core.prichal59.ru", "https://prichalcore.bothost.tech"}


def remember_cookie(response, secret="", seconds=0):
    response.headers.append("Set-Cookie", f"{COOKIE}={secret}; Max-Age={seconds}; Path=/api/web/resume; Secure; HttpOnly; SameSite=None; Partitioned")
    response.headers["Cache-Control"] = "no-store"


def issue_session(db, uid, request=None, response=None, remember=False):
    now = datetime.utcnow()
    db.execute(delete(WebSession).where(WebSession.expires <= now))
    ua = request.headers.get("user-agent","") if request else ""
    os = next((name for name in ("Android","iPhone","iPad","Windows","Macintosh","Linux") if name in ua), "Устройство")
    browser = next((name for tag,name in (("Edg/","Edge"),("YaBrowser","Яндекс"),("Firefox","Firefox"),("Chrome","Chrome"),("Safari","Safari")) if tag in ua),"Браузер")
    secret = secrets.token_urlsafe(32)
    raw = digest("access:"+secret)
    lifetime = timedelta(days=7) if remember else timedelta(hours=12)
    if response is not None:
        remember_cookie(response, secret if remember else "", int(lifetime.total_seconds()) if remember else 0)
    db.add(WebSession(user_id=uid, digest=digest(raw), device=browser+" · "+os, started=now, expires=now+lifetime))
    db.commit()
    return {"token":raw}


def update_password(db, account, old, new):
    if len(new)<12 or not new.strip() or old == new:
        raise HTTPException(400, "Выберите другой пароль длиной от 12 до 256 символов")
    account.password_hash = derive(new)
    account.temporary_until = None
    revoke(db, account.user_id)


@router.post("/login")
def login(request: Request, response: Response, data=Depends(fields), db=Depends(get_db)):
    name = data.get("identifier","").strip().lower()
    password = data.get("password","")
    number = phone(name)
    throttle(db, "source:"+(request.client.host if request.client else "unknown"), 600)
    throttle(db, "id:"+(number or name), 15)
    condition = WebAccount.login == name
    if number:
        condition = WebAccount.employee_id == phone_owner(db, number)
    uid = db.scalar(select(WebAccount.user_id).where(condition))
    row = credentials(db, uid) if uid else None
    if not row:
        derive(password)
        raise HTTPException(401, DENIED)
    account, e, u = row
    if not matches(password, account.password_hash) or not eligible(e,u):
        raise HTTPException(401, DENIED)
    if (number and phone(e.phone)!=number) or (not number and account.login!=name):
        raise HTTPException(401, DENIED)
    if account.temporary_until:
        if account.temporary_until <= datetime.utcnow():
            raise HTTPException(401, DENIED)
        if "new_password" not in data:
            return {"change_required":True}
        update_password(db, account, password, data["new_password"])
    return issue_session(db, uid, request, response, data.get("remember")=="yes" and request.headers.get("origin") in ORIGINS)


@router.post("/resume")
def resume(request: Request, response: Response, db=Depends(get_db)):
    secret = request.cookies.get(COOKIE)
    if not secret or request.headers.get("origin") not in ORIGINS or request.headers.get("content-type")!="application/json":
        raise HTTPException(401, "Войдите снова")
    raw = digest("access:"+secret)
    workspace_user("Bearer "+raw, db)
    response.headers["Cache-Control"] = "no-store"
    return {"token":raw}


def current(authorization: str = Header(""), db=Depends(get_db)):
    raw = authorization.removeprefix("Bearer ")
    token = digest(raw)
    session = db.get(WebSession, token)
    if authorization.startswith("Bearer ") and session and session.expires > datetime.utcnow():
        row = credentials(db, session.user_id)
        if row and eligible(row[1],row[2]) and not row[0].temporary_until and db.scalar(
                select(WebSession.digest).where(WebSession.digest==token)):
            return (*row,session)
    raise HTTPException(401, "Сеанс завершён. Войдите снова.")


@router.get("/sessions")
def sessions(identity=Depends(current), db=Depends(get_db)):
    me = identity[3]
    rows = db.scalars(select(WebSession).where(WebSession.user_id==me.user_id,
        WebSession.expires>datetime.utcnow()).order_by(WebSession.started.desc()))
    return [dict(id=digest(s.digest), current=s.digest==me.digest, device=s.device or "Браузер",
                 started=s.started.isoformat()+"Z" if s.started else None, expires=s.expires.isoformat()+"Z") for s in rows]


@router.post("/sessions/revoke")
def close_device(data=Depends(fields), identity=Depends(current), db=Depends(get_db)):
    me = identity[3]
    for s in db.scalars(select(WebSession).where(WebSession.user_id==me.user_id, WebSession.digest!=me.digest)):
        if data.get("id") in ("others",digest(s.digest)):
            db.delete(s)
    db.commit()
    return {"ok":True}


@router.get("/me")
def profile(identity=Depends(current), db=Depends(get_db)):
    a,e,u,_ = identity
    stores = db.scalars(select(Store.name).where(Store.active.is_(True),
                        Store.id.in_(assigned_store_ids(db,u))).order_by(Store.name)).all()
    return dict(name=e.full_name, login=a.login, phone=e.phone, position=e.position,
                role=role_key(u), stores=stores, phone_ready=phone_owner(db,phone(e.phone))==e.id)


@router.post("/password")
def change(request: Request, response: Response, data=Depends(fields), authorization: str=Header(""), db=Depends(get_db)):
    throttle(db, "change:"+authorization, 10)
    a,_,u,_ = current(authorization, db)
    old = data.get("password","")
    if not matches(old, a.password_hash):
        raise HTTPException(400, "Неверный текущий пароль")
    update_password(db, a, old, data.get("new_password",""))
    return issue_session(db,u.id,request,response)


@router.post("/logout")
def logout(response: Response, identity=Depends(current), db=Depends(get_db)):
    remember_cookie(response)
    db.delete(identity[3])
    db.commit()
    return {"ok":True}



def workspace_user(authorization: str = Header(""), db=Depends(get_db)):
    # Single read without FOR UPDATE: parallel module requests must not serialize.
    # Bind both sides of the employee link and recheck access on every request.
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Войдите на сайт")
    user = db.scalar(select(User).select_from(WebSession)
        .join(WebAccount, WebAccount.user_id == WebSession.user_id)
        .join(User, User.id == WebAccount.user_id)
        .join(Employee, Employee.id == WebAccount.employee_id)
        .where(WebSession.digest == digest(authorization[7:]),
               WebSession.expires > datetime.utcnow(),
               WebAccount.temporary_until.is_(None),
               Employee.user_id == User.id, Employee.active.is_(True),
               Employee.employment_status != "fired",
               User.active.is_(True), User.status == "active"))
    if user is None:
        raise HTTPException(401, "Сеанс завершён. Войдите снова.")
    return user


@router.post("/probe")
def probe(db=Depends(get_db)):
    # Same preflight and database as login. No credentials or staff data.
    from sqlalchemy.exc import SQLAlchemyError
    try:
        db.execute(select(WebAccount.user_id, Employee.phone, User.status,
                          WebSession.expires, WebThrottle.until)
            .select_from(WebAccount)
            .join(Employee, Employee.id==WebAccount.employee_id)
            .join(User, User.id==WebAccount.user_id)
            .outerjoin(WebSession, WebSession.user_id==WebAccount.user_id)
            .outerjoin(WebThrottle, WebThrottle.key==WebSession.digest)
            .limit(0))
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, "Не удалось проверить таблицы входа Core")
    return {"ok": True, "version": "1.7.39"}
