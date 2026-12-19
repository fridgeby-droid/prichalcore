from fastapi import FastAPI
from app.api import operations,achievements,ranking,targets,performance,metrics,transfers,order_attachments,price_lists,core_directories,media,auth,admin,reference,orders,order_settings,work_schedule,employees,shifts,inspections,tasks_v2,cash,mentoring,plans,ratings,broadcasts,photos,dashboard,ai,knowledge,testing,profile,telegram_delivery,admin_center


def register_routers(app:FastAPI, *, web=False):
    for router in [operations.router,achievements.router,ranking.router,targets.router,performance.router,metrics.router,transfers.router,order_attachments.router,price_lists.router,core_directories.router,media.router,auth.router,admin.router,reference.router,orders.router,order_settings.router,work_schedule.router,employees.router,shifts.router,inspections.router,tasks_v2.router,cash.router,mentoring.router,plans.router,ratings.router,broadcasts.router,photos.router,dashboard.router,ai.router,knowledge.router,testing.router,profile.router,telegram_delivery.router,admin_center.router]:
        if web and router is auth.router:
            # A web session can read the same role, scopes and navigation, but
            # cannot mint a Telegram session through this endpoint.
            app.add_api_route("/api/auth/me", auth.me, methods=["GET"])
            continue
        if web and router is ai.router:
            continue
        app.include_router(router)
