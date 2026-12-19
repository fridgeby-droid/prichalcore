from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import (
    String, Integer, BigInteger, Boolean, DateTime, Date, ForeignKey, Numeric,
    Text, UniqueConstraint, Index, JSON
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.database import Base


def now_utc():
    return datetime.utcnow()


class Store(Base):
    __tablename__ = "stores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="seller", index=True)
    role_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class UserStore(Base):
    __tablename__ = "user_stores"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(256), index=True)
    position: Mapped[str] = mapped_column(String(32), default="seller", index=True)
    employment_status: Mapped[str] = mapped_column(String(32), default="working", index=True)
    hire_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(240), nullable=True)
    primary_store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    app_theme: Mapped[str] = mapped_column(String(16), default="light")
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class EmployeeStore(Base):
    __tablename__ = "employee_stores"
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)



class DashboardPreference(Base):
    __tablename__ = "dashboard_preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    layout_json: Mapped[list | dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)

class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class Supplier(Base):
    saby_transfer: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    deadline_time: Mapped[str] = mapped_column(String(5), default="10:00")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("supplier_id", "name", name="uq_category_supplier_name"),)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(240), index=True)
    unit: Mapped[str] = mapped_column(String(64), default="шт")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)



class StoreProduct(Base):
    __tablename__ = "store_products"
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class StoreSupplierSchedule(Base):
    __tablename__ = "store_supplier_schedule"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int] = mapped_column(Integer, index=True)  # 0=Mon
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("store_id", "supplier_id", "weekday", name="uq_store_supplier_weekday"),)


class Transfer(Base):
    __tablename__ = "saby_transfers"
    id: Mapped[int] = mapped_column(Integer,primary_key=True)
    store_id: Mapped[int] = mapped_column(Integer)
    day: Mapped[str] = mapped_column(String(10))
    actor: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    state: Mapped[str] = mapped_column(String(32),default="sending")
    remote_id: Mapped[str|None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime,default=now_utc)
    @property
    def number(self):
        return f"CORE-{self.id:04d}"


class Order(Base):
    transfer_id: Mapped[int|None] = mapped_column(ForeignKey("saby_transfers.id"))
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    accepted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[float] = mapped_column(Numeric(18, 6))
    snapshot_name: Mapped[str | None] = mapped_column(String(240), nullable=True)
    snapshot_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ShiftTemplate(Base):
    __tablename__ = "shift_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    shift_kind: Mapped[str] = mapped_column(String(32), default="morning", index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class ShiftTemplateField(Base):
    __tablename__ = "shift_template_fields"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("shift_templates.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(240))
    field_type: Mapped[str] = mapped_column(String(32), default="text")
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    options_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    __table_args__ = (UniqueConstraint("template_id", "key", name="uq_shift_field_key"),)


class ShiftReport(Base):
    __tablename__ = "shift_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("shift_templates.id", ondelete="RESTRICT"), index=True)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    work_assignment_id: Mapped[int | None] = mapped_column(ForeignKey("work_shift_assignments.id", ondelete="SET NULL"), nullable=True, index=True)
    work_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    shift_kind: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class ShiftReportValue(Base):
    __tablename__ = "shift_report_values"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("shift_reports.id", ondelete="CASCADE"), index=True)
    field_id: Mapped[int] = mapped_column(ForeignKey("shift_template_fields.id", ondelete="RESTRICT"), index=True)
    value_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)


class ShiftReviewRemark(Base):
    __tablename__ = "shift_review_remarks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("shift_reports.id", ondelete="CASCADE"), index=True)
    field_id: Mapped[int | None] = mapped_column(ForeignKey("shift_template_fields.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    remark: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class ShiftReviewEvent(Base):
    __tablename__ = "shift_review_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("shift_reports.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(48), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class InspectionTemplate(Base):
    __tablename__ = "inspection_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class InspectionTemplateStore(Base):
    __tablename__ = "inspection_template_stores"
    template_id: Mapped[int] = mapped_column(ForeignKey("inspection_templates.id", ondelete="CASCADE"), primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)


class InspectionTemplateField(Base):
    __tablename__ = "inspection_template_fields"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("inspection_templates.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(240))
    field_type: Mapped[str] = mapped_column(String(32), default="boolean")
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    options_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    creates_violation_on_false: Mapped[bool] = mapped_column(Boolean, default=False)
    help_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    allow_comment: Mapped[bool] = mapped_column(Boolean, default=True)
    require_photo: Mapped[bool] = mapped_column(Boolean, default=False)
    default_severity: Mapped[str] = mapped_column(String(32), default="medium")
    violation_rule_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    __table_args__ = (UniqueConstraint("template_id", "key", name="uq_inspection_field_key"),)


class Inspection(Base):
    __tablename__ = "inspections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("inspection_templates.id", ondelete="RESTRICT"), index=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    score: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class InspectionValue(Base):
    __tablename__ = "inspection_values"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id", ondelete="CASCADE"), index=True)
    field_id: Mapped[int] = mapped_column(ForeignKey("inspection_template_fields.id", ondelete="RESTRICT"), index=True)
    value_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    manual_violation: Mapped[bool] = mapped_column(Boolean, default=False)
    severity: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Violation(Base):
    __tablename__ = "violations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    inspection_id: Mapped[int | None] = mapped_column(ForeignKey("inspections.id", ondelete="SET NULL"), nullable=True, index=True)
    field_id: Mapped[int | None] = mapped_column(ForeignKey("inspection_template_fields.id", ondelete="SET NULL"), nullable=True, index=True)
    inspection_value_id: Mapped[int | None] = mapped_column(ForeignKey("inspection_values.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), default="medium", index=True)
    status: Mapped[str] = mapped_column(String(32), default="open", index=True)
    task_v2_id: Mapped[int | None] = mapped_column(ForeignKey("tasks_v2.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    assigned_to: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(32), default="medium", index=True)
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    require_photo: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_minutes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CashCollection(Base):
    __tablename__ = "cash_collections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    collected_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    handed_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(32), default="collected", index=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    handed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Mentorship(Base):
    __tablename__ = "mentorships"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    trainee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    start_date: Mapped[date] = mapped_column(Date, default=date.today)
    stage: Mapped[str] = mapped_column(String(120), default="start")
    result_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class TargetMonth(Base):
    __tablename__ = "target_months"
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"),primary_key=True)
    month: Mapped[date] = mapped_column(Date,primary_key=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14,2),nullable=True)
    revision: Mapped[int] = mapped_column(Integer)
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime,default=now_utc,onupdate=now_utc)


class PlanFact(Base):
    __tablename__ = "plan_fact"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    period_type: Mapped[str] = mapped_column(String(32), default="monthly", index=True)
    period_date: Mapped[date] = mapped_column(Date, index=True)
    plan: Mapped[float] = mapped_column(Numeric(14, 2))
    fact: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    source: Mapped[str] = mapped_column(String(32), default="manual")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint("store_id", "period_type", "period_date", name="uq_planfact_store_period"),)


class Broadcast(Base):
    __tablename__ = "broadcasts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    role_targets: Mapped[list | None] = mapped_column(JSON, nullable=True)
    store_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    send_time: Mapped[str] = mapped_column(String(5))
    weekdays: Mapped[list | None] = mapped_column(JSON, nullable=True)
    button_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    button_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class NotificationLog(Base):
    __tablename__ = "notification_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(64), index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class PhotoRequest(Base):
    __tablename__ = "photo_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    label: Mapped[str | None] = mapped_column(String(240), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="waiting", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    telegram_file_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    label: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class StoredObject(Base):
    __tablename__ = "stored_objects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_file_id: Mapped[str] = mapped_column(Text, unique=True, index=True)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    s3_key: Mapped[str] = mapped_column(Text, unique=True)
    mime_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class UnitOfMeasure(Base):
    __tablename__ = "units_of_measure"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    short_name: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class ProductOrderLimit(Base):
    __tablename__ = "product_order_limits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), nullable=True, index=True)
    min_qty: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    max_qty: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    step_qty: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    __table_args__ = (UniqueConstraint("product_id", "store_id", name="uq_product_limit_store"),)


class OrderScheduleRule(Base):
    __tablename__ = "order_schedule_rules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    schedule_type: Mapped[str] = mapped_column(String(24), default="order", index=True)  # order/delivery
    weekday: Mapped[int] = mapped_column(Integer, index=True)  # 0=Mon
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    __table_args__ = (UniqueConstraint("store_id", "supplier_id", "schedule_type", "weekday", name="uq_order_schedule_rule"),)


class PriceListUploadRequest(Base):
    __tablename__ = "price_list_upload_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(240), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="waiting", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class PriceList(Base):
    __tablename__ = "price_lists"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    telegram_file_id: Mapped[str] = mapped_column(Text)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(200), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class WorkShiftAssignment(Base):
    __tablename__ = "work_shift_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)  # legacy v1.3
    work_date: Mapped[date] = mapped_column(Date, index=True)
    shift_type: Mapped[str] = mapped_column(String(16), index=True)  # day/night
    slot: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (
        UniqueConstraint("employee_id", "work_date", name="uq_work_shift_employee_date"),
        UniqueConstraint("store_id", "work_date", "shift_type", "slot", name="uq_work_shift_store_date_slot"),
    )


class WorkAbsence(Base):
    __tablename__ = "work_absences"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)  # legacy v1.3
    date_from: Mapped[date] = mapped_column(Date, index=True)
    date_to: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)  # day_off/vacation/sick/training
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class WorkScheduleChange(Base):
    __tablename__ = "work_schedule_changes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(32), index=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)  # legacy v1.3
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    change_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    old_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    new_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class WorkSubstitution(Base):
    __tablename__ = "work_substitutions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    work_date: Mapped[date] = mapped_column(Date, index=True)
    shift_type: Mapped[str] = mapped_column(String(16), index=True)
    absent_employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    replacement_employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    absent_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)  # legacy v1.3
    replacement_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)  # legacy v1.3
    reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)

class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)




class RoleDefinition(Base):
    __tablename__ = "role_definitions"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    system: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    base_role: Mapped[str] = mapped_column(String(32), default="seller", index=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)

class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_key: Mapped[str] = mapped_column(ForeignKey("role_definitions.key", ondelete="CASCADE"), primary_key=True)
    permission_key: Mapped[str] = mapped_column(String(160), primary_key=True)
    access_level: Mapped[str] = mapped_column(String(16), default="hidden", index=True)
    data_scope: Mapped[str] = mapped_column(String(16), default="own", index=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)

class AdminAuditLog(Base):
    __tablename__ = "admin_audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(120), index=True)
    entity_type: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    details_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)

Index("ix_orders_store_supplier_created", Order.store_id, Order.supplier_id, Order.created_at)
Index("ix_tasks_assignee_status_deadline", Task.assigned_to, Task.status, Task.deadline)
Index("ix_shift_store_kind_submitted", ShiftReport.store_id, ShiftReport.shift_kind, ShiftReport.submitted_at)
Index("ix_inspection_store_completed", Inspection.store_id, Inspection.completed_at)
Index("ix_work_shift_store_date_type", WorkShiftAssignment.store_id, WorkShiftAssignment.work_date, WorkShiftAssignment.shift_type)
Index("ix_work_shift_user_date", WorkShiftAssignment.user_id, WorkShiftAssignment.work_date)
Index("ix_work_absence_user_dates", WorkAbsence.user_id, WorkAbsence.date_from, WorkAbsence.date_to)
Index("ix_work_sub_store_date", WorkSubstitution.store_id, WorkSubstitution.work_date, WorkSubstitution.shift_type)

# --- Tasks v2: multi-recipient, store targets, checklists, review, comments and attachments ---
class TaskV2(Base):
    __tablename__ = "tasks_v2"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(300), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(32), default="medium", index=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    require_photo: Mapped[bool] = mapped_column(Boolean, default=False)
    require_file: Mapped[bool] = mapped_column(Boolean, default=False)
    require_comment: Mapped[bool] = mapped_column(Boolean, default=False)
    recurrence: Mapped[str] = mapped_column(String(32), default="none", index=True)
    recurrence_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class TaskTarget(Base):
    __tablename__ = "task_targets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    target_type: Mapped[str] = mapped_column(String(32), index=True)  # employee/store
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)


class TaskAssignee(Base):
    __tablename__ = "task_assignees"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    source_store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    __table_args__ = (UniqueConstraint("task_id", "employee_id", name="uq_task_assignee_employee"),)


class TaskChecklistItem(Base):
    __tablename__ = "task_checklist_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(String(500))
    require_photo: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class TaskChecklistProgress(Base):
    __tablename__ = "task_checklist_progress"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assignee_id: Mapped[int] = mapped_column(ForeignKey("task_assignees.id", ondelete="CASCADE"), index=True)
    checklist_item_id: Mapped[int] = mapped_column(ForeignKey("task_checklist_items.id", ondelete="CASCADE"), index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint("assignee_id", "checklist_item_id", name="uq_task_checklist_progress"),)


class TaskComment(Base):
    __tablename__ = "task_comments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("task_assignees.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(32), default="comment", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class TaskHistory(Base):
    __tablename__ = "task_history_v2"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("task_assignees.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    details_json: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class TaskAttachmentRequest(Base):
    __tablename__ = "task_attachment_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    assignee_id: Mapped[int] = mapped_column(ForeignKey("task_assignees.id", ondelete="CASCADE"), index=True)
    checklist_item_id: Mapped[int | None] = mapped_column(ForeignKey("task_checklist_items.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # photo/file
    label: Mapped[str | None] = mapped_column(String(240), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="waiting", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class TaskAttachment(Base):
    __tablename__ = "task_attachments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks_v2.id", ondelete="CASCADE"), index=True)
    assignee_id: Mapped[int] = mapped_column(ForeignKey("task_assignees.id", ondelete="CASCADE"), index=True)
    checklist_item_id: Mapped[int | None] = mapped_column(ForeignKey("task_checklist_items.id", ondelete="SET NULL"), nullable=True, index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    telegram_file_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    label: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)

# --- Knowledge base v1.7.2 -------------------------------------------------

class KnowledgeSection(Base):
    __tablename__ = "knowledge_sections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_sections.id", ondelete="CASCADE"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(180), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon: Mapped[str | None] = mapped_column(String(32), nullable=True)
    role_access: Mapped[list | None] = mapped_column(JSON, nullable=True)  # empty/null = all roles
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint("parent_id", "name", name="uq_knowledge_section_parent_name"),)


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    section_id: Mapped[int] = mapped_column(ForeignKey("knowledge_sections.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(300), index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_html: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)  # draft/published/archived
    tags_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    position_tags_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    required_ack: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc, index=True)


class KnowledgeAcknowledgement(Base):
    __tablename__ = "knowledge_acknowledgements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("knowledge_articles.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    revision: Mapped[int] = mapped_column(Integer)
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    __table_args__ = (UniqueConstraint("article_id", "user_id", "revision", name="uq_knowledge_ack_article_user_revision"),)


class KnowledgeMediaUploadRequest(Base):
    __tablename__ = "knowledge_media_upload_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("knowledge_articles.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # photo/video
    status: Mapped[str] = mapped_column(String(32), default="waiting", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class KnowledgeMedia(Base):
    __tablename__ = "knowledge_media"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=True, index=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("knowledge_articles.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # photo/video
    telegram_file_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    caption: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


class KnowledgeArticleLink(Base):
    __tablename__ = "knowledge_article_links"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("knowledge_articles.id", ondelete="CASCADE"), index=True)
    module_key: Mapped[str] = mapped_column(String(64), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    label: Mapped[str | None] = mapped_column(String(180), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


Index("ix_knowledge_section_parent_active", KnowledgeSection.parent_id, KnowledgeSection.active, KnowledgeSection.sort_order)
Index("ix_knowledge_article_section_status", KnowledgeArticle.section_id, KnowledgeArticle.status, KnowledgeArticle.updated_at)
Index("ix_knowledge_media_article_kind", KnowledgeMedia.article_id, KnowledgeMedia.kind)
Index("ix_knowledge_link_module_entity", KnowledgeArticleLink.module_key, KnowledgeArticleLink.entity_id)

# --- Testing v1.7.3 --------------------------------------------------------

class TrainingTest(Base):
    __tablename__ = "training_tests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(240), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)  # draft/published/archived
    linked_article_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_articles.id", ondelete="SET NULL"), nullable=True, index=True)
    auto_assign_on_ack: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    auto_due_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pass_percent: Mapped[int] = mapped_column(Integer, default=80)
    time_limit_minutes: Mapped[int] = mapped_column(Integer, default=20)
    attempts_allowed: Mapped[int] = mapped_column(Integer, default=1)
    questions_to_draw: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shuffle_questions: Mapped[bool] = mapped_column(Boolean, default=True)
    shuffle_options: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc, index=True)


class TrainingQuestion(Base):
    __tablename__ = "training_questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("training_tests.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    question_type: Mapped[str] = mapped_column(String(32), default="single", index=True)  # single/multiple/text
    accepted_text_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    explanation_internal: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    media_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=True, index=True)
    image_telegram_file_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_telegram_file_unique_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    image_mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class TrainingQuestionOption(Base):
    __tablename__ = "training_question_options"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("training_questions.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class TrainingAssignment(Base):
    __tablename__ = "training_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("training_tests.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(32), default="manual", index=True)  # manual/article_ack
    status: Mapped[str] = mapped_column(String(32), default="assigned", index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    retry_unlocked: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint("test_id", "employee_id", name="uq_training_assignment_test_employee"),)


class TrainingAttempt(Base):
    __tablename__ = "training_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("training_assignments.id", ondelete="CASCADE"), index=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("training_tests.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    attempt_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)  # active/submitted/timeout
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    score_percent: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True, index=True)
    question_order_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    option_order_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class TrainingAttemptAnswer(Base):
    __tablename__ = "training_attempt_answers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("training_attempts.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("training_questions.id", ondelete="RESTRICT"), index=True)
    selected_option_ids_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    text_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint("attempt_id", "question_id", name="uq_training_answer_attempt_question"),)


class TrainingQuestionMediaRequest(Base):
    __tablename__ = "training_question_media_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("training_questions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="waiting", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)


Index("ix_training_question_test_active", TrainingQuestion.test_id, TrainingQuestion.active, TrainingQuestion.sort_order)
Index("ix_training_assignment_employee_status", TrainingAssignment.employee_id, TrainingAssignment.status, TrainingAssignment.due_at)
Index("ix_training_attempt_employee_status", TrainingAttempt.employee_id, TrainingAttempt.status, TrainingAttempt.expires_at)

# --- Telegram delivery / routing v1.7.5 ------------------------------------

class TelegramDestination(Base):
    __tablename__ = "telegram_destinations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    chat_type: Mapped[str] = mapped_column(String(32), default="group", index=True)
    title: Mapped[str] = mapped_column(String(240), index=True)
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    registered_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class TelegramRoute(Base):
    __tablename__ = "telegram_routes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)  # order_accepted / handover_accepted
    target_type: Mapped[str] = mapped_column(String(32), index=True)  # supplier / store
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    destination_id: Mapped[int] = mapped_column(ForeignKey("telegram_destinations.id", ondelete="CASCADE"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint("event_type", "target_type", "target_id", name="uq_telegram_route_target"),)


class TelegramDeliveryLog(Base):
    __tablename__ = "telegram_delivery_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    destination_id: Mapped[int | None] = mapped_column(ForeignKey("telegram_destinations.id", ondelete="SET NULL"), nullable=True, index=True)
    recipient_employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)  # sent/error/skipped
    dedupe_key: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class TelegramMessageTemplate(Base):
    __tablename__ = "telegram_message_templates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(240))
    body_html: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    button_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    button_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    button_target: Mapped[str] = mapped_column(String(24), default="miniapp")  # miniapp/custom/none
    button_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    send_media: Mapped[bool] = mapped_column(Boolean, default=True)
    media_order: Mapped[str] = mapped_column(String(24), default="text_first")  # text_first/media_first
    photo_caption: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


class EmployeeNotificationPreference(Base):
    __tablename__ = "employee_notification_preferences"
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)


Index("ix_telegram_route_event_target", TelegramRoute.event_type, TelegramRoute.target_type, TelegramRoute.target_id)
Index("ix_telegram_delivery_entity", TelegramDeliveryLog.entity_type, TelegramDeliveryLog.entity_id, TelegramDeliveryLog.created_at)
Index("ix_telegram_template_event_active", TelegramMessageTemplate.event_type, TelegramMessageTemplate.active)


class MediaAsset(Base):
    __tablename__ = "media_assets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    s3_key: Mapped[str] = mapped_column(Text, unique=True)
    thumbnail_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str] = mapped_column(String(120), default="image/jpeg")
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    legacy_file_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class MediaUpload(Base):
    __tablename__ = "media_uploads"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_key: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[int] = mapped_column(Integer)
    context_json: Mapped[dict] = mapped_column(JSON, default=dict)
    temporary_key: Mapped[str] = mapped_column(Text, unique=True)
    expected_size: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    lease_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error: Mapped[str | None] = mapped_column(String(240), nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    __table_args__ = (UniqueConstraint("user_id", "request_key", name="uq_media_upload_request"),)


class MediaAudit(Base):
    __tablename__ = "media_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    media_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class TelegramInbox(Base):
    __tablename__ = "telegram_inbox"
    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    payload_json: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)


class CoreDirectoryState(Base):
    __tablename__ = 'core_directory_state'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default='never')
    error: Mapped[str | None] = mapped_column(String(240), nullable=True)


class CoreDirectoryLink(Base):
    __tablename__ = 'core_directory_links'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    saby_id: Mapped[str] = mapped_column(String(128))
    store_id: Mapped[int | None] = mapped_column(ForeignKey('stores.id', ondelete='SET NULL'), nullable=True, unique=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey('employees.id', ondelete='SET NULL'), nullable=True, index=True)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    label: Mapped[str | None] = mapped_column(String(256), nullable=True)
    updated_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc, onupdate=now_utc)
    __table_args__ = (UniqueConstraint('kind', 'saby_id', name='uq_core_directory_identity'),)


class ImportedPriceList(Base):
    __tablename__='imported_price_lists'
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    connection: Mapped[str]=mapped_column(String(128))
    base_url: Mapped[str]=mapped_column(String(500))
    point_id: Mapped[str]=mapped_column(String(128))
    external_id: Mapped[str]=mapped_column(String(128))
    name: Mapped[str]=mapped_column(String(240))
    supplier_id: Mapped[int]=mapped_column(ForeignKey('suppliers.id'))
    revision: Mapped[str|None]=mapped_column(String(128),nullable=True)
    fetched_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    synced_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    status: Mapped[str]=mapped_column(String(24),default='idle',index=True)
    error: Mapped[str|None]=mapped_column(String(240),nullable=True)
    job_token: Mapped[str|None]=mapped_column(String(36),nullable=True)
    lease_until: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    next_sync_at: Mapped[datetime|None]=mapped_column(DateTime,nullable=True)
    failures: Mapped[int]=mapped_column(Integer,default=0)
    auto_sync: Mapped[bool]=mapped_column(Boolean,default=False)
    __table_args__=(UniqueConstraint('connection','base_url','point_id','external_id',name='uq_imported_price_source'),)


class ImportedPriceItem(Base):
    __tablename__='imported_price_items'
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    price_list_id: Mapped[int]=mapped_column(ForeignKey('imported_price_lists.id'),index=True)
    external_id: Mapped[str]=mapped_column(String(128))
    product_id: Mapped[int]=mapped_column(ForeignKey('products.id',ondelete='RESTRICT'),unique=True)
    present: Mapped[bool]=mapped_column(Boolean,default=True)
    step: Mapped[object|None]=mapped_column(Numeric(18,6),nullable=True)
    confirmed_unit: Mapped[str|None]=mapped_column(String(64),nullable=True)
    source_name: Mapped[str|None]=mapped_column(String(255),nullable=True)
    nom_number: Mapped[str|None]=mapped_column(String(255),nullable=True)
    source_unit: Mapped[str|None]=mapped_column(String(64),nullable=True)
    overrides: Mapped[dict]=mapped_column(JSON,default=dict)
    images: Mapped[list]=mapped_column(JSON,default=list)
    __table_args__=(UniqueConstraint('price_list_id','external_id',name='uq_imported_price_item'),)


class ImportedPriceImage(Base):
    __tablename__='imported_price_images'
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    item_id: Mapped[int]=mapped_column(ForeignKey('imported_price_items.id'),index=True)
    external_id: Mapped[str]=mapped_column(String(128))
    etag: Mapped[str|None]=mapped_column(String(160),nullable=True)
    sha256: Mapped[str|None]=mapped_column(String(64),nullable=True)
    media_id: Mapped[str|None]=mapped_column(ForeignKey('media_assets.id'),nullable=True)
    error: Mapped[str|None]=mapped_column(String(240),nullable=True)
    __table_args__=(UniqueConstraint('item_id','external_id',name='uq_imported_price_image'),)


class OrderAttachment(Base):
    __tablename__ = 'order_attachments'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id', ondelete='CASCADE'), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    filename: Mapped[str] = mapped_column(String(200))
    mime_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer)
    s3_key: Mapped[str] = mapped_column(String(1024))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_utc)

class WebAccount(Base):
    __tablename__ = "web_accounts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), unique=True)
    login: Mapped[str] = mapped_column(String(48), unique=True)
    password_hash: Mapped[str] = mapped_column(String(160))
    temporary_until: Mapped[datetime | None] = mapped_column(DateTime)


class WebSession(Base):
    device: Mapped[str | None] = mapped_column(String(80), nullable=True)
    started: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    __tablename__ = "web_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("web_accounts.user_id", ondelete="CASCADE"), index=True)
    expires: Mapped[datetime] = mapped_column(DateTime, index=True)


class WebThrottle(Base):
    __tablename__ = "web_throttle"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer)
    until: Mapped[datetime] = mapped_column(DateTime, index=True)



class Badge(Base):
    __tablename__="badges"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    config: Mapped[dict]=mapped_column(JSON)
    revision: Mapped[int]=mapped_column(Integer,default=1)


class EarnedBadge(Base):
    __tablename__="earned_badges"
    employee_id: Mapped[int]=mapped_column(ForeignKey("employees.id",ondelete="CASCADE"),primary_key=True)
    badge_id: Mapped[int]=mapped_column(ForeignKey("badges.id"),primary_key=True)
    snapshot: Mapped[dict]=mapped_column(JSON)
    xp: Mapped[int]=mapped_column(Integer)
    awarded_at: Mapped[datetime]=mapped_column(DateTime,default=now_utc)
    issued_by: Mapped[int | None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"),nullable=True)
    notice: Mapped[str]=mapped_column(String(20),index=True)


class BadgeState(Base):
    __tablename__="badge_state"
    id: Mapped[int]=mapped_column(Integer,primary_key=True)
    enabled: Mapped[bool]=mapped_column(Boolean,default=False)
    notify: Mapped[bool]=mapped_column(Boolean,default=True)
    updated: Mapped[datetime | None]=mapped_column(DateTime,nullable=True)
    attempted: Mapped[datetime | None]=mapped_column(DateTime,nullable=True)
    error: Mapped[str | None]=mapped_column(String(200),nullable=True)
    progress: Mapped[dict]=mapped_column(JSON,default=dict)
