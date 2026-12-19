from __future__ import annotations

from contextlib import contextmanager
import base64
import binascii
import os
from pathlib import Path
import time
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.core.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


def normalize_database_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    return url


_engine = None
SessionLocal = None


def _database_ssl_ca_path() -> str | None:
    """Materialize a PostgreSQL CA certificate supplied via environment.

    DATABASE_SSL_CA_B64 should contain the base64-encoded PEM certificate.
    The certificate is written to /tmp because the container filesystem outside
    the application directory should not be assumed to be writable/persistent.
    """
    raw = os.getenv("DATABASE_SSL_CA_B64", "").strip()
    if not raw:
        return None

    try:
        pem = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RuntimeError("DATABASE_SSL_CA_B64 is not valid base64") from exc

    if b"-----BEGIN CERTIFICATE-----" not in pem or b"-----END CERTIFICATE-----" not in pem:
        raise RuntimeError("DATABASE_SSL_CA_B64 does not contain a PEM certificate")

    ca_path = Path("/tmp/prichal_core_postgres_root.crt")
    if not ca_path.exists() or ca_path.read_bytes() != pem:
        ca_path.write_bytes(pem)
        ca_path.chmod(0o600)
    return str(ca_path)


def get_engine():
    global _engine, SessionLocal
    if _engine is None:
        if not DATABASE_URL:
            raise RuntimeError("DATABASE_URL is not configured")
        url = normalize_database_url(DATABASE_URL)
        kwargs = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        else:
            connect_args = {}
            sslmode = os.getenv("DATABASE_SSLMODE", "").strip()
            if sslmode:
                connect_args["sslmode"] = sslmode
            ca_path = _database_ssl_ca_path()
            if not ca_path:
                bundled_ca = Path("/app/certs/timeweb-root.crt")
                if bundled_ca.exists():
                    ca_path = str(bundled_ca)
            if ca_path:
                connect_args["sslrootcert"] = ca_path
            if connect_args:
                kwargs["connect_args"] = connect_args
            kwargs.update({"pool_size": int(os.getenv("DB_POOL_SIZE","5")), "max_overflow": int(os.getenv("DB_MAX_OVERFLOW","10")), "pool_recycle": int(os.getenv("DB_POOL_RECYCLE","300")), "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT","30"))})
        _engine = create_engine(url, **kwargs)
        from app.services.metrics import install
        install(_engine)
        SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def _postgres_schedule_upgrade(engine):
    """Upgrade v1.3 schedule tables in place without deleting schedule history."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "work_shift_assignments" not in tables:
        return
    with engine.begin() as conn:
        def add_col(table: str, col: str, ddl: str):
            cols = {x["name"] for x in inspect(conn).get_columns(table)}
            if col not in cols:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {ddl}'))

        add_col("work_shift_assignments", "employee_id", "employee_id INTEGER REFERENCES employees(id) ON DELETE CASCADE")
        add_col("work_absences", "employee_id", "employee_id INTEGER REFERENCES employees(id) ON DELETE CASCADE")
        add_col("work_schedule_changes", "employee_id", "employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL")
        add_col("work_substitutions", "absent_employee_id", "absent_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL")
        add_col("work_substitutions", "replacement_employee_id", "replacement_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL")

        # v1.3 required user_id for assignments/absences. v1.4 allows employees without Telegram accounts.
        conn.execute(text("ALTER TABLE work_shift_assignments ALTER COLUMN user_id DROP NOT NULL"))
        conn.execute(text("ALTER TABLE work_absences ALTER COLUMN user_id DROP NOT NULL"))

        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_work_shift_employee_date ON work_shift_assignments(employee_id, work_date)"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_work_shift_employee_date_idx ON work_shift_assignments(employee_id, work_date) WHERE employee_id IS NOT NULL"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_work_absence_employee_dates ON work_absences(employee_id, date_from, date_to)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_work_change_employee ON work_schedule_changes(employee_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_work_sub_absent_employee ON work_substitutions(absent_employee_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_work_sub_replacement_employee ON work_substitutions(replacement_employee_id)"))


def _seed_employees_from_users():
    from app.db.models import AppSetting, Employee, EmployeeStore, User, UserStore
    get_engine()
    db = SessionLocal()
    try:
        marker = db.get(AppSetting, "employee_model_migrated_v14")
        if marker and marker.value_json is True:
            return
        users = list(db.scalars(select(User).order_by(User.id)).all())
        for u in users:
            employee = db.scalar(select(Employee).where(Employee.user_id == u.id))
            if not employee and u.telegram_id is not None:
                employee = db.scalar(select(Employee).where(Employee.telegram_id == u.telegram_id))
            if not employee:
                employee = Employee(
                    full_name=u.full_name or u.username or str(u.telegram_id),
                    position=u.role if u.role in {"seller", "mentor", "manager", "operations_director", "leader", "admin"} else "seller",
                    employment_status="working" if u.status == "active" and u.active else "trainee",
                    telegram_id=u.telegram_id,
                    user_id=u.id,
                    active=True,
                )
                db.add(employee)
                db.flush()
            else:
                if employee.user_id is None:
                    employee.user_id = u.id
                if employee.telegram_id is None:
                    employee.telegram_id = u.telegram_id
            user_store_ids = list(db.scalars(select(UserStore.store_id).where(UserStore.user_id == u.id)).all())
            existing = set(db.scalars(select(EmployeeStore.store_id).where(EmployeeStore.employee_id == employee.id)).all())
            for sid in user_store_ids:
                if sid not in existing:
                    db.add(EmployeeStore(employee_id=employee.id, store_id=sid))
        marker = db.get(AppSetting, "employee_model_migrated_v14")
        if not marker:
            db.add(AppSetting(key="employee_model_migrated_v14", value_json=True))
        else:
            marker.value_json = True
        db.commit()
    finally:
        db.close()


def _backfill_schedule_employee_ids(engine):
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if dialect == "postgresql":
            conn.execute(text("""
                UPDATE work_shift_assignments w
                SET employee_id = e.id
                FROM employees e
                WHERE w.employee_id IS NULL AND w.user_id = e.user_id
            """))
            conn.execute(text("""
                UPDATE work_absences w
                SET employee_id = e.id
                FROM employees e
                WHERE w.employee_id IS NULL AND w.user_id = e.user_id
            """))
            conn.execute(text("""
                UPDATE work_schedule_changes w
                SET employee_id = e.id
                FROM employees e
                WHERE w.employee_id IS NULL AND w.user_id = e.user_id
            """))
            conn.execute(text("""
                UPDATE work_substitutions w
                SET absent_employee_id = e.id
                FROM employees e
                WHERE w.absent_employee_id IS NULL AND w.absent_user_id = e.user_id
            """))
            conn.execute(text("""
                UPDATE work_substitutions w
                SET replacement_employee_id = e.id
                FROM employees e
                WHERE w.replacement_employee_id IS NULL AND w.replacement_user_id = e.user_id
            """))
        else:
            # Fresh SQLite test databases already have the new columns; this only handles legacy rows if present.
            conn.execute(text("UPDATE work_shift_assignments SET employee_id=(SELECT id FROM employees WHERE employees.user_id=work_shift_assignments.user_id) WHERE employee_id IS NULL AND user_id IS NOT NULL"))
            conn.execute(text("UPDATE work_absences SET employee_id=(SELECT id FROM employees WHERE employees.user_id=work_absences.user_id) WHERE employee_id IS NULL AND user_id IS NOT NULL"))
            conn.execute(text("UPDATE work_schedule_changes SET employee_id=(SELECT id FROM employees WHERE employees.user_id=work_schedule_changes.user_id) WHERE employee_id IS NULL AND user_id IS NOT NULL"))
            conn.execute(text("UPDATE work_substitutions SET absent_employee_id=(SELECT id FROM employees WHERE employees.user_id=work_substitutions.absent_user_id) WHERE absent_employee_id IS NULL AND absent_user_id IS NOT NULL"))
            conn.execute(text("UPDATE work_substitutions SET replacement_employee_id=(SELECT id FROM employees WHERE employees.user_id=work_substitutions.replacement_user_id) WHERE replacement_employee_id IS NULL AND replacement_user_id IS NOT NULL"))



def _postgres_handover_upgrade(engine):
    """Upgrade the handover/review schema in place without deleting existing data."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "shift_reports" not in tables:
        return
    with engine.begin() as conn:
        def add_col(table: str, col: str, ddl: str):
            cols = {x["name"] for x in inspect(conn).get_columns(table)}
            if col not in cols:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {ddl}'))

        add_col("shift_reports", "employee_id", "employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL")
        add_col("shift_reports", "work_assignment_id", "work_assignment_id INTEGER REFERENCES work_shift_assignments(id) ON DELETE SET NULL")
        add_col("shift_reports", "work_date", "work_date DATE")
        add_col("shift_reports", "revision", "revision INTEGER NOT NULL DEFAULT 1")
        add_col("shift_reports", "review_comment", "review_comment TEXT")
        add_col("shift_reports", "reviewed_by", "reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL")
        add_col("shift_reports", "reviewed_at", "reviewed_at TIMESTAMP")

        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_shift_reports_employee ON shift_reports(employee_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_shift_reports_assignment ON shift_reports(work_assignment_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_shift_reports_work_date ON shift_reports(work_date)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_shift_reports_reviewed_at ON shift_reports(reviewed_at)"))


def _backfill_handover_employee_ids(engine):
    """Connect legacy reports to employees when a linked Telegram user exists."""
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("""
                UPDATE shift_reports r
                SET employee_id = e.id
                FROM employees e
                WHERE r.employee_id IS NULL AND r.submitted_by = e.user_id
            """))
        else:
            conn.execute(text("UPDATE shift_reports SET employee_id=(SELECT id FROM employees WHERE employees.user_id=shift_reports.submitted_by) WHERE employee_id IS NULL"))


def _postgres_inspection_upgrade(engine):
    """Upgrade inspections to v1.7 without deleting existing inspection history."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "inspections" not in tables:
        return
    with engine.begin() as conn:
        def add_col(table: str, col: str, ddl: str):
            cols = {x["name"] for x in inspect(conn).get_columns(table)}
            if col not in cols:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {ddl}'))

        add_col("inspection_templates", "description", "description TEXT")
        add_col("inspection_templates", "updated_at", "updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")

        add_col("inspection_template_fields", "help_text", "help_text VARCHAR(500)")
        add_col("inspection_template_fields", "allow_comment", "allow_comment BOOLEAN NOT NULL DEFAULT TRUE")
        add_col("inspection_template_fields", "require_photo", "require_photo BOOLEAN NOT NULL DEFAULT FALSE")
        add_col("inspection_template_fields", "default_severity", "default_severity VARCHAR(32) NOT NULL DEFAULT 'medium'")
        add_col("inspection_template_fields", "violation_rule_json", "violation_rule_json JSONB")

        add_col("inspections", "status", "status VARCHAR(32) NOT NULL DEFAULT 'completed'")
        add_col("inspections", "started_at", "started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
        # Draft inspections do not have completed_at until the manager finishes them.
        conn.execute(text("ALTER TABLE inspections ALTER COLUMN completed_at DROP NOT NULL"))
        conn.execute(text("UPDATE inspections SET status='completed' WHERE status IS NULL"))
        conn.execute(text("UPDATE inspections SET started_at=COALESCE(started_at, completed_at, CURRENT_TIMESTAMP)"))

        add_col("inspection_values", "comment", "comment TEXT")
        add_col("inspection_values", "manual_violation", "manual_violation BOOLEAN NOT NULL DEFAULT FALSE")
        add_col("inspection_values", "severity", "severity VARCHAR(32)")

        add_col("violations", "field_id", "field_id INTEGER REFERENCES inspection_template_fields(id) ON DELETE SET NULL")
        add_col("violations", "inspection_value_id", "inspection_value_id INTEGER REFERENCES inspection_values(id) ON DELETE SET NULL")
        add_col("violations", "comment", "comment TEXT")
        add_col("violations", "task_v2_id", "task_v2_id INTEGER REFERENCES tasks_v2(id) ON DELETE SET NULL")

        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_inspections_status ON inspections(status)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_inspections_started_at ON inspections(started_at)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_violations_field_id ON violations(field_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_violations_value_id ON violations(inspection_value_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_violations_task_v2_id ON violations(task_v2_id)"))



def _postgres_profile_upgrade(engine):
    """Add personal profile fields without dropping employee history."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "employees" not in tables:
        return
    with engine.begin() as conn:
        def add_col(table: str, col: str, ddl: str):
            cols = {x["name"] for x in inspect(conn).get_columns(table)}
            if col not in cols:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {ddl}'))

        add_col("employees", "phone", "phone VARCHAR(64)")
        add_col("employees", "email", "email VARCHAR(240)")
        add_col("employees", "primary_store_id", "primary_store_id INTEGER REFERENCES stores(id) ON DELETE SET NULL")
        add_col("employees", "app_theme", "app_theme VARCHAR(16) NOT NULL DEFAULT 'light'")
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_employees_primary_store_id ON employees(primary_store_id)"))


def _postgres_telegram_upgrade(engine):
    """Add Telegram delivery audit fields to legacy orders without deleting history."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "orders" not in tables:
        return
    with engine.begin() as conn:
        def add_col(table: str, col: str, ddl: str):
            cols = {x["name"] for x in inspect(conn).get_columns(table)}
            if col not in cols:
                conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {ddl}'))
        add_col("orders", "accepted_by", "accepted_by INTEGER REFERENCES users(id) ON DELETE SET NULL")
        add_col("orders", "accepted_at", "accepted_at TIMESTAMP")
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_orders_accepted_by ON orders(accepted_by)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_orders_accepted_at ON orders(accepted_at)"))

def _seed_knowledge_sections():
    from app.db.models import KnowledgeSection
    get_engine()
    db = SessionLocal()
    try:
        roles = ["seller", "mentor", "manager", "operations_director", "leader", "admin"]
        seeds = [
            ("Регламенты", "📘", 10),
            ("Безопасность", "🛡️", 20),
            ("Обучение", "🎓", 30),
        ]
        for name, icon, order in seeds:
            row = db.scalar(select(KnowledgeSection).where(KnowledgeSection.parent_id.is_(None), KnowledgeSection.name == name))
            if not row:
                db.add(KnowledgeSection(name=name, icon=icon, role_access=roles, sort_order=order, active=True))
        db.commit()
    finally:
        db.close()



def _seed_telegram_message_templates():
    from app.services.message_templates import seed_default_templates
    get_engine()
    db = SessionLocal()
    try:
        seed_default_templates(db)
        db.commit()
    finally:
        db.close()


def _postgres_admin_center_upgrade(engine):
    inspector=inspect(engine)
    if "users" not in set(inspector.get_table_names()): return
    with engine.begin() as conn:
        cols={x["name"] for x in inspect(conn).get_columns("users")}
        if "role_key" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN role_key VARCHAR(64)"))
        conn.execute(text("UPDATE users SET role_key=role WHERE role_key IS NULL"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_role_key ON users(role_key)"))

def _seed_admin_roles():
    from app.db.models import RoleDefinition, RolePermission, User, AppSetting
    from app.core.permissions import all_keys
    get_engine(); db=SessionLocal()
    try:
        defs=[
            ("seller","Продавец",True,"seller",False),
            ("mentor","Наставник",True,"mentor",True),
            ("manager","Управляющий",True,"manager",False),
            ("operations_director","Операционный директор",True,"operations_director",False),
            ("leader","Руководитель",True,"leader",False),
            ("admin","Администратор",True,"admin",False),
        ]
        for key,name,system,base,hidden in defs:
            r=db.get(RoleDefinition,key)
            if not r:
                r=RoleDefinition(key=key,name=name,system=system,base_role=base,hidden=hidden,archived=False);db.add(r)
            else:
                r.name=name;r.system=system;r.base_role=base;r.hidden=hidden
        db.flush()
        keys=all_keys()
        for key,name,system,base,hidden in defs:
            existing={x.permission_key:x for x in db.scalars(select(RolePermission).where(RolePermission.role_key==key)).all()}
            for pk in keys:
                if pk in existing or pk=="metrics.view" or pk.startswith(("targets.","ranking.","badges.","ops.")): continue
                level="hidden"; scope="own"
                if key=="admin": level="edit"; scope="network"
                elif key in {"operations_director","leader"}: level="edit"; scope="network"
                elif key=="manager":
                    scope="stores"
                    if pk.startswith(("dashboard.","orders.","schedule.","shifts.","tasks.","inspections.","employees.","knowledge.","testing.")): level="edit"
                    if pk.startswith("telegram."): level="view"
                    if pk=="telegram.templates": level="hidden"
                elif key in {"seller","mentor"}:
                    scope="own"
                    if pk in {"dashboard.next_shift","dashboard.my_tasks","dashboard.overdue_tasks","dashboard.required_knowledge","dashboard.assigned_tests","dashboard.handover_due","orders.list","orders.create","orders.edit_new","orders.schedule_view","schedule.my","shifts.submit","shifts.history","tasks.my","knowledge.read","testing.take","testing.catalog"}: level="edit" if pk in {"orders.create","orders.edit_new","shifts.submit","testing.take"} else "view"
                db.add(RolePermission(role_key=key,permission_key=pk,access_level=level,data_scope=scope))
        for u in db.scalars(select(User)).all():
            if getattr(u,"role_key",None) is None: u.role_key=u.role
        modules=db.get(AppSetting,"module_states")
        default={"cash":False,"mentoring":False,"plans":False,"ratings":False,"broadcasts":False}
        if not modules: db.add(AppSetting(key="module_states",value_json=default))
        db.commit()
    finally: db.close()


def _postgres_performance_upgrade(engine):
    """Indexes used by the hot paths of the MiniApp dashboard and badges.

    CREATE INDEX IF NOT EXISTS keeps this safe for existing Bothost databases
    and for repeated deploys.
    """
    with engine.begin() as conn:
        statements = [
            "CREATE INDEX IF NOT EXISTS ix_orders_status_store_created ON orders(status, store_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_task_assignees_employee_status_created ON task_assignees(employee_id, status, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_task_assignees_status_task ON task_assignees(status, task_id)",
            "CREATE INDEX IF NOT EXISTS ix_shift_reports_store_status_submitted ON shift_reports(store_id, status, submitted_at)",
            "CREATE INDEX IF NOT EXISTS ix_shift_reports_employee_status_submitted ON shift_reports(employee_id, status, submitted_at)",
            "CREATE INDEX IF NOT EXISTS ix_training_assignments_employee_status_created ON training_assignments(employee_id, status, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_inspections_store_status_completed ON inspections(store_id, status, completed_at)",
            "CREATE INDEX IF NOT EXISTS ix_employee_stores_store_employee ON employee_stores(store_id, employee_id)",
            "CREATE INDEX IF NOT EXISTS ix_photos_entity_created ON photos(entity_type, entity_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_work_shift_employee_date_type ON work_shift_assignments(employee_id, work_date, shift_type)",
            "CREATE INDEX IF NOT EXISTS ix_telegram_delivery_status_created ON telegram_delivery_logs(status, created_at)",
        ]
        for ddl in statements:
            conn.execute(text(ddl))

def _init_legacy():
    from app.db import models  # noqa: F401
    engine = get_engine()
    # New employee tables are created first; legacy schedule tables are preserved.
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        _postgres_schedule_upgrade(engine)
        _postgres_handover_upgrade(engine)
        _postgres_inspection_upgrade(engine)
        _postgres_profile_upgrade(engine)
        _postgres_telegram_upgrade(engine)
        _postgres_admin_center_upgrade(engine)
        _postgres_performance_upgrade(engine)
    from app.db.media_migration import upgrade
    upgrade(engine)
    _seed_employees_from_users()
    _seed_knowledge_sections()
    _seed_telegram_message_templates()
    _seed_admin_roles()
    _backfill_schedule_employee_ids(engine)
    _backfill_handover_employee_ids(engine)


def init_db():
    from app.db import models
    engine=get_engine()
    # A version row avoids schema reflection, seed and backfill on every restart.
    with engine.connect() as lock:
        if engine.dialect.name=='postgresql':
            lock.execute(text("SELECT pg_advisory_lock(714118)"));lock.commit()
        try:
            lock.execute(text("CREATE TABLE IF NOT EXISTS core_schema_versions (version VARCHAR(64) PRIMARY KEY)"));lock.commit()
            done=set(lock.execute(text("SELECT version FROM core_schema_versions")).scalars());lock.commit()
            if 'legacy-1.7.11' not in done:
                _init_legacy()
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('legacy-1.7.11')"));lock.commit()
            if 'media-1.7.12' not in done:
                models.MediaAsset.__table__.create(engine,checkfirst=True)
                models.MediaUpload.__table__.create(engine,checkfirst=True)
                models.MediaAudit.__table__.create(engine,checkfirst=True)
                models.TelegramInbox.__table__.create(engine,checkfirst=True)
                from app.db.media_migration import upgrade
                upgrade(engine)
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('media-1.7.12')"));lock.commit()
            if 'directories-1.7.15' not in done:
                models.CoreDirectoryState.__table__.create(engine,checkfirst=True)
                models.CoreDirectoryLink.__table__.create(engine,checkfirst=True)
                lock.execute(text("INSERT INTO core_directory_state(id,status) VALUES (1,'never') ON CONFLICT (id) DO NOTHING"))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('directories-1.7.15')"));lock.commit()
            if 'price-lists-1.7.16' not in done:
                from app.db.price_migration import upgrade as upgrade_prices
                upgrade_prices(engine)
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('price-lists-1.7.16')"));lock.commit()
            if 'usability-1.7.19' not in done:
                from app.db.usability_migration import upgrade as upgrade_usability
                upgrade_usability(engine)
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('usability-1.7.19')"));lock.commit()
            if 'order-attachments-1.7.32' not in done:
                # Existing installations skip _init_legacy/create_all. Register
                # this table explicitly and commit DDL + marker atomically.
                models.OrderAttachment.__table__.create(lock,checkfirst=True)
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('order-attachments-1.7.32')"));lock.commit()
            if 'web-1.7.33' not in done:
                for model in (models.WebAccount, models.WebSession, models.WebThrottle):
                    model.__table__.create(lock,checkfirst=True)
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('web-1.7.33')"))
                lock.commit()
            if 'web-1.7.36' not in done:
                from sqlalchemy import inspect
                if engine.dialect.name == "postgresql":
                    lock.execute(text("ALTER TABLE users ALTER COLUMN telegram_id DROP NOT NULL"))
                columns = {c["name"] for c in inspect(lock).get_columns("web_sessions")}
                if "device" not in columns:
                    lock.execute(text("ALTER TABLE web_sessions ADD COLUMN device VARCHAR(80)"))
                if "started" not in columns:
                    lock.execute(text("ALTER TABLE web_sessions ADD COLUMN started TIMESTAMP"))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('web-1.7.36')"))
                lock.commit()
            if 'nom-number-1.7.37' not in done:
                from sqlalchemy import inspect
                if "nom_number" not in {col["name"] for col in inspect(lock).get_columns("imported_price_items")}:
                    lock.execute(text("ALTER TABLE imported_price_items ADD COLUMN nom_number VARCHAR(255)"))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('nom-number-1.7.37')"))
                lock.commit()
            if 'transfers-1.7.38' not in done:
                from sqlalchemy import inspect
                models.Transfer.__table__.create(lock,checkfirst=True)
                for table,col,ddl in [('orders','transfer_id','INTEGER REFERENCES saby_transfers(id)'),
                                     ('suppliers','saby_transfer','BOOLEAN NOT NULL DEFAULT FALSE')]:
                    if col not in {x['name'] for x in inspect(lock).get_columns(table)}:
                        lock.execute(text(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}'))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('transfers-1.7.38')"))
                lock.commit()
            if 'metrics-1.7.40' not in done:
                lock.execute(text("""
                    INSERT INTO role_permissions(role_key,permission_key,access_level,data_scope,updated_at)
                    SELECT key,'metrics.view','view',
                      CASE WHEN key IN ('leader','operations_director','admin') THEN 'network'
                           WHEN key='manager' THEN 'stores' ELSE 'own' END, CURRENT_TIMESTAMP
                    FROM role_definitions
                    WHERE key IN ('seller','mentor','manager','leader','operations_director','admin')
                    ON CONFLICT(role_key,permission_key) DO NOTHING
                """))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('metrics-1.7.40')"))
                lock.commit()
            if 'targets-1.7.41' not in done:
                models.TargetMonth.__table__.create(lock,checkfirst=True)
                lock.execute(text("""
                    INSERT INTO role_permissions(role_key,permission_key,access_level,data_scope,updated_at)
                    SELECT key,'targets.view','view',
                      CASE WHEN key IN ('leader','operations_director','admin') THEN 'network'
                           ELSE 'stores' END, CURRENT_TIMESTAMP
                    FROM role_definitions
                    WHERE key IN ('seller','mentor','manager','leader','operations_director','admin')
                    ON CONFLICT(role_key,permission_key) DO NOTHING
                """))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('targets-1.7.41')"))
                lock.commit()
            if 'ranking-1.7.42' not in done:
                lock.execute(text("""
                    INSERT INTO role_permissions(role_key,permission_key,access_level,data_scope,updated_at)
                    SELECT key,'ranking.view','view',
                      CASE WHEN key IN ('leader','operations_director','admin') THEN 'network'
                           ELSE 'stores' END, CURRENT_TIMESTAMP
                    FROM role_definitions
                    WHERE key IN ('seller','mentor','manager','leader','operations_director','admin')
                    ON CONFLICT(role_key,permission_key) DO NOTHING
                """))
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('ranking-1.7.42')"))
                lock.commit()
            if 'ops-1.7.45' not in done:
                lock.execute(models.AppSetting.__table__.insert().values(key='ops.control',value_json={}))
                for k,level in [('ops.view','view'),('ops.edit','edit')]:
                    lock.execute(text("""
                        INSERT INTO role_permissions(role_key,permission_key,access_level,data_scope,updated_at)
                        SELECT key,:k,:level,CASE WHEN key='manager' THEN 'stores' ELSE 'network' END,CURRENT_TIMESTAMP
                        FROM role_definitions WHERE key IN ('admin','leader','operations_director','manager')
                        ON CONFLICT(role_key,permission_key) DO NOTHING
                    """),{'k':k,'level':level})
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('ops-1.7.45')"))
                lock.commit()
            if 'badges-1.7.43' not in done:
                from app.services.achievements import setup
                setup(lock)
                lock.execute(text("INSERT INTO core_schema_versions(version) VALUES ('badges-1.7.43')"))
                lock.commit()
        finally:
            if engine.dialect.name=='postgresql':
                # A failed DDL leaves PostgreSQL's transaction aborted. Roll it
                # back before unlocking so the original migration error survives.
                lock.rollback()
                lock.execute(text("SELECT pg_advisory_unlock(714118)"));lock.commit()


def db_health():
    engine = get_engine()
    sample_count = 10
    total_started = time.perf_counter()
    checkout_started = time.perf_counter()

    conn = engine.connect()
    checked_out_at = time.perf_counter()
    query_samples_ms = []
    probe = None
    db_name = "unknown"
    metadata_ms = 0.0
    transaction_finish_ms = 0.0

    try:
        for _ in range(sample_count):
            query_started = time.perf_counter()
            probe = conn.execute(text("SELECT 1")).scalar_one()
            query_finished = time.perf_counter()
            query_samples_ms.append((query_finished - query_started) * 1000)

        metadata_started=time.perf_counter()
        db_name=conn.execute(text("SELECT current_database()")).scalar_one() if engine.dialect.name=="postgresql" else engine.dialect.name
        metadata_ms=(time.perf_counter()-metadata_started)*1000
    finally:
        release_started = time.perf_counter()
        try:
            transaction_started=time.perf_counter()
            conn.rollback()
            transaction_finish_ms=(time.perf_counter()-transaction_started)*1000
        finally:
            pool_return_started=time.perf_counter()
            conn.close()
            released_at = time.perf_counter()

    total_finished = time.perf_counter()
    ordered = sorted(query_samples_ms)
    p95_index = max(0, min(len(ordered) - 1, int((len(ordered) - 1) * 0.95 + 0.999999)))

    return {
        "database": engine.dialect.name,
        "probe": probe,
        "database_name": db_name,
        "sample_count": sample_count,
        "checkout_ms": round((checked_out_at - checkout_started) * 1000, 2),
        "query_warm_avg_ms": round(sum(query_samples_ms[1:])/len(query_samples_ms[1:]),2),
        "query_warm_median_ms": round(sorted(query_samples_ms[1:])[len(query_samples_ms[1:])//2],2),
        "metadata_ms": round(metadata_ms,2),
        "transaction_finish_ms": round(transaction_finish_ms,2),
        "pool_return_ms": round((released_at-pool_return_started)*1000,2),
        "query_first_ms": round(query_samples_ms[0], 2),
        "query_min_ms": round(min(query_samples_ms), 2),
        "query_avg_ms": round(sum(query_samples_ms) / len(query_samples_ms), 2),
        "query_max_ms": round(max(query_samples_ms), 2),
        "query_p95_ms": round(ordered[p95_index], 2),
        "query_samples_ms": [round(v, 2) for v in query_samples_ms],
        "release_ms": round((released_at - release_started) * 1000, 2),
        "total_ms": round((total_finished - total_started) * 1000, 2),
        "connection_mode": "sqlalchemy_pool_checkout_single_connection",
    }


@contextmanager
def session_scope():
    get_engine()
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db():
    get_engine()
    db = SessionLocal()
    try:
        from app.services.metrics import request_metrics
        metrics=request_metrics.get()
        started=time.perf_counter()
        db.connection()
        if metrics is not None: metrics["db_acquire_ms"]=(time.perf_counter()-started)*1000
        yield db
    finally:
        db.close()
