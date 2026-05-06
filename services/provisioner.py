"""
services/provisioner.py
------------------------
Provisions a brand-new tenant:
  1. Creates a fresh SQLite DB file (local) or uses supplied Postgres URL
  2. Runs create_all() to build all HRMS tables
  3. Runs startup migrations (ALTER TABLE additions)
  4. Seeds default data: admin user, departments, letter templates
  5. Registers the tenant in the master DB

Usage:
    from services.provisioner import provision_tenant
    tenant = provision_tenant(
        name='Acme Ltd.',
        slug='acme',
        admin_email='admin@acme.com',
        admin_password='Acme@1234',
        plan='starter',
        db_url=None,      # None = auto SQLite; supply Postgres URL for prod
    )
"""

import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker


def _make_local_db_url(slug: str) -> str:
    base = os.path.dirname(os.path.dirname(__file__))  # project root
    path = os.path.join(base, f'tenant_{slug}.db')
    return f'sqlite:///{path}'


def provision_tenant(name: str, slug: str, admin_email: str,
                     admin_password: str, plan: str = 'starter',
                     db_url: str = None) -> dict:
    """
    Create a new tenant database, seed it, and register it in master DB.
    Returns the created Tenant as a dict.
    Raises ValueError on duplicate slug or provisioning failure.
    """
    from master_db import MasterSession, Tenant

    admin_email = admin_email.lower().strip()

    # ── Validate slug uniqueness ──────────────────────────────────
    session = MasterSession()
    try:
        if session.query(Tenant).filter_by(slug=slug).first():
            raise ValueError(f"Tenant slug '{slug}' already exists")
    finally:
        MasterSession.remove()

    # ── Pick DB URL ───────────────────────────────────────────────
    if not db_url:
        db_url = _make_local_db_url(slug)

    # ── Build engine & create tables ──────────────────────────────
    is_sqlite = db_url.startswith('sqlite')
    engine_kwargs = {'connect_args': {'check_same_thread': False}} if is_sqlite else {'pool_pre_ping': True}
    engine = create_engine(db_url, **engine_kwargs)

    # Import all models so SQLAlchemy's metadata is populated
    from models import db
    from models.user import User
    from models.department import Department
    from models.employee import Employee, BankDetail
    from models.payroll import SalaryStructure, Payslip
    from models.document import Document
    from models.letter import LetterTemplate, GeneratedLetter
    from models.attendance import Leave, Attendance, AuditLog
    from models.company import CompanySettings

    # Create all tables in the new tenant DB
    db.metadata.create_all(engine)

    # ── Run migrations ────────────────────────────────────────────
    _run_tenant_migrations(engine)

    # ── Seed initial data ─────────────────────────────────────────
    Session = sessionmaker(bind=engine)
    ts = Session()
    try:
        # Admin user — check by exact email so a leftover admin from a prior
        # failed provisioning attempt (different email) doesn't block creation.
        existing = ts.query(User).filter_by(email=admin_email).first()
        if existing:
            existing.role = 'admin'
            existing.set_password(admin_password)
        else:
            admin = User(email=admin_email, role='admin')
            admin.set_password(admin_password)
            ts.add(admin)

        # Default departments
        for dept in ['Engineering', 'Human Resources', 'Finance', 'Sales',
                     'Marketing', 'Operations', 'Legal', 'Design']:
            if not ts.query(Department).filter_by(name=dept).first():
                ts.add(Department(name=dept))

        # Company settings with tenant name
        if not ts.query(CompanySettings).first():
            ts.add(CompanySettings(company_name=name))

        ts.commit()

        # Letter templates
        _seed_letter_templates(ts)
        ts.commit()
    except Exception as e:
        ts.rollback()
        raise RuntimeError(f"Seed failed: {e}") from e
    finally:
        ts.close()

    # ── Register in master DB ─────────────────────────────────────
    master = MasterSession()
    try:
        tenant = Tenant(
            name=name,
            slug=slug,
            db_url=db_url,
            plan=plan,
            admin_email=admin_email,
            is_active=True,
        )
        master.add(tenant)
        master.commit()
        result = tenant.to_dict()
    except Exception as e:
        master.rollback()
        raise RuntimeError(f"Master DB registration failed: {e}") from e
    finally:
        MasterSession.remove()

    print(f"[OK] Tenant '{slug}' provisioned: {db_url}")
    return result


def _run_tenant_migrations(engine):
    """Apply ALTER TABLE additions to a tenant DB (SQLite + Postgres safe)."""
    is_sqlite = str(engine.url).startswith('sqlite')
    if is_sqlite:
        # SQLite: just try each ALTER TABLE; silently skip if column already exists
        migrations = [
            "ALTER TABLE company_settings ADD COLUMN show_signature_on_payslip BOOLEAN NOT NULL DEFAULT 1",
            "ALTER TABLE company_settings ADD COLUMN show_stamp_on_payslip BOOLEAN NOT NULL DEFAULT 1",
            "ALTER TABLE employees ADD COLUMN pf_number VARCHAR(22)",
        ]
    else:
        migrations = [
            "ALTER TABLE company_settings ADD COLUMN IF NOT EXISTS show_signature_on_payslip BOOLEAN NOT NULL DEFAULT TRUE",
            "ALTER TABLE company_settings ADD COLUMN IF NOT EXISTS show_stamp_on_payslip BOOLEAN NOT NULL DEFAULT TRUE",
            "ALTER TABLE employees ADD COLUMN IF NOT EXISTS pf_number VARCHAR(22)",
        ]
    with engine.connect() as conn:
        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
            except Exception:
                conn.rollback()  # Column likely already exists — safe to ignore


def _seed_letter_templates(session):
    """Seed default letter templates into a tenant DB session."""
    from services.letter_engine import DEFAULT_TEMPLATES
    from models.letter import LetterTemplate
    for lt_type, lt_data in DEFAULT_TEMPLATES.items():
        if not session.query(LetterTemplate).filter_by(letter_type=lt_type).first():
            session.add(LetterTemplate(
                letter_type=lt_type,
                title=lt_data['title'],
                content_html=lt_data['content_html'],
            ))
