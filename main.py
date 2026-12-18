from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import APP_ENV, AUTO_SET_WEBHOOK, ENABLE_SCHEDULER, LOG_LEVEL, PORT, TELEGRAM_WEBHOOK_SECRET
from app.db.database import init_db, db_health
from app.main_app import register_routers
from app.services.telegram import set_webhook
from app.services.telegram_inbox import accept_update
from starlette.concurrency import run_in_threadpool
from app.services.metrics import request_metrics
from app.services.media import start_worker, stop_worker
from app.services.price_import import start_worker as start_price_worker, stop_worker as stop_price_worker
from app.services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=getattr(logging, LOG_LEVEL.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log=logging.getLogger("prichal-core")
BASE=Path(__file__).resolve().parent

@asynccontextmanager
async def lifespan(app:FastAPI):
    init_db()
    if AUTO_SET_WEBHOOK:
        try:log.info("Telegram webhook: %s",set_webhook())
        except Exception as e:log.exception("Webhook setup failed: %s",e)
    if ENABLE_SCHEDULER:
        try:start_scheduler();log.info("Scheduler started")
        except Exception as e:log.exception("Scheduler start failed: %s",e)
    start_worker()
    start_price_worker()
    yield
    stop_price_worker()
    stop_worker()
    stop_scheduler()

app=FastAPI(title="Причал Core",version="1.7.38",lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)

@app.middleware("http")
async def performance_headers(request: Request, call_next):
    started = time.perf_counter()
    metrics={"sql_count":0,"sql_ms":0.0}
    ctx=request_metrics.set(metrics)
    try:
        response = await call_next(request)
    finally:
        request_metrics.reset(ctx)
    response.headers["X-DB-Acquire-ms"]=f'{metrics.get("db_acquire_ms",0):.1f}'
    response.headers["X-SQL-Count"]=str(metrics["sql_count"])
    response.headers["X-SQL-Time-ms"]=f'{metrics["sql_ms"]:.1f}'
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Process-Time-ms"] = f"{elapsed_ms:.1f}"
    if request.url.path.startswith(("/static/order-tools.1.7.31.","/static/screens.1.7.31.","/static/app.1.7.31.","/static/media.1.7.31.","/static/cache.1.7.31.","/static/directories.1.7.31.","/static/prices.1.7.31.")):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    if request.url.path.startswith("/api/") and elapsed_ms >= 150:
        log.info("Slow API %.1f ms %s %s sql_count=%d sql_ms=%.1f db_acquire_ms=%.1f", elapsed_ms, request.method, request.url.path, metrics["sql_count"], metrics["sql_ms"], metrics.get("db_acquire_ms",0.0))
    return response

register_routers(app)
from app.api import web_access
from fastapi.middleware.cors import CORSMiddleware
app.include_router(web_access.admin)
web_app=FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
web_app.include_router(web_access.router)
from app.core.security import get_current_user
web_app.dependency_overrides[get_current_user] = web_access.workspace_user
web_app.include_router(web_access.admin)
register_routers(web_app, web=True)
web_cors=CORSMiddleware(web_app, allow_origins=["https://core.prichal59.ru"],
                       allow_credentials=True, allow_methods=["POST","GET","PUT","PATCH","DELETE"], expose_headers=["Content-Disposition"], allow_headers=["Authorization","Content-Type"])
app.mount("/api/web",web_cors)
app.mount("/web",StaticFiles(directory=BASE/"web",html=True),name="web")
app.mount("/static",StaticFiles(directory=BASE/"miniapp"),name="static")

@app.get("/")
def root():return {"service":"prichal-core","version":"1.7.38","miniapp":"/miniapp"}

@app.get("/health")
def health():return {"status":"ok","service":"prichal-core","version":"1.7.38","environment":APP_ENV}

@app.get("/db-health")
def database_health():
    try:return {"status":"ok","database":"postgresql",**db_health()}
    except Exception as e:return JSONResponse(status_code=503,content={"status":"error","detail":str(e)})

@app.get("/miniapp")
def miniapp():return FileResponse(BASE/"miniapp"/"index.html",headers={"Cache-Control":"no-store, no-cache, must-revalidate, max-age=0","Pragma":"no-cache","Expires":"0"})

@app.get("/setwebhook")
def webhook_setup():
    try:return set_webhook()
    except Exception as e:raise HTTPException(500,str(e))

@app.post("/telegram/webhook")
async def telegram_webhook(request:Request,x_telegram_bot_api_secret_token:str|None=Header(default=None)):
    if TELEGRAM_WEBHOOK_SECRET and x_telegram_bot_api_secret_token!=TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(403,"Invalid webhook secret")
    update=await request.json()
    await run_in_threadpool(accept_update,update)
    return {"ok":True}

if __name__=="__main__":
    import uvicorn
    uvicorn.run("main:app",host="0.0.0.0",port=PORT,reload=False)
