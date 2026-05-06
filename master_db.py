"""
master_db.py
------------
Standalone SQLAlchemy engine + session for the MASTER database.
The master DB stores the tenant registry and super-admin accounts.
It is intentionally separate from Flask-SQLAlchemy's `db` object
so that tenant switching never affects it.

Local  : master.db (SQLite file in project root)
Prod   : Set MASTER_DATABASE_URL env var to a Postgres URL
"""

import os
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
from sqlalchemy.pool import StaticPool
from datetime import datetime

# ── Engine ────────────────────────────────────────────────────────────────
MASTER_DB_URL = os.environ.get(
    'MASTER_DATABASE_URL',
    f"sqlite:///{os.path.join(os.path.dirname(__file__), 'master.db')}"
)

_connect_args = {'check_same_thread': False} if MASTER_DB_URL.startswith('sqlite') else {}
_pool_kwargs  = {'poolclass': StaticPool}     if MASTER_DB_URL.startswith('sqlite') else {}

master_engine = create_engine(MASTER_DB_URL, connect_args=_connect_args, **_pool_kwargs)

MasterBase = declarative_base()
_SessionFactory = sessionmaker(bind=master_engine)
MasterSession   = scoped_session(_SessionFactory)


# ── Models ────────────────────────────────────────────────────────────────

class Tenant(MasterBase):
    """One row per company / tenant."""
    __tablename__ = 'tenants'

    id         = Column(Integer, primary_key=True)
    name       = Column(String(120), nullable=False)          # "Acme Ltd."
    slug       = Column(String(40),  nullable=False, unique=True)  # "acme" → subdomain
    db_url     = Column(Text,        nullable=False)           # SQLAlchemy DB URL
    plan       = Column(String(30),  default='starter')        # starter / pro / enterprise
    is_active  = Column(Boolean,     default=True)
    created_at = Column(DateTime,    default=datetime.utcnow)
    admin_email= Column(String(120), nullable=True)            # initial admin email

    def to_dict(self):
        return {
            'id':          self.id,
            'name':        self.name,
            'slug':        self.slug,
            'plan':        self.plan,
            'is_active':   self.is_active,
            'admin_email': self.admin_email,
            'created_at':  self.created_at.isoformat() if self.created_at else None,
        }


class SuperAdmin(MasterBase):
    """Super-admin accounts that can manage tenants."""
    __tablename__ = 'super_admins'

    id            = Column(Integer, primary_key=True)
    email         = Column(String(120), nullable=False, unique=True)
    password_hash = Column(String(256), nullable=False)
    created_at    = Column(DateTime, default=datetime.utcnow)

    def set_password(self, pw):
        from werkzeug.security import generate_password_hash
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        from werkzeug.security import check_password_hash
        return check_password_hash(self.password_hash, pw)


# ── Init ──────────────────────────────────────────────────────────────────

def init_master_db():
    """Create master tables and seed super-admin if not present."""
    MasterBase.metadata.create_all(master_engine)
    session = MasterSession()
    try:
        if not session.query(SuperAdmin).first():
            sa = SuperAdmin(email='superadmin@hrms.com')
            sa.set_password('SuperAdmin@123')
            session.add(sa)
            session.commit()
            print("[OK] Super-admin created: superadmin@hrms.com / SuperAdmin@123")

        # Seed CloudEon as the first tenant (pointing at existing DB)
        if not session.query(Tenant).filter_by(slug='cloudeon').first():
            existing_db = os.environ.get('DATABASE_URL', f"sqlite:///{os.path.join(os.path.dirname(__file__), 'hrms_local.db')}")
            t = Tenant(
                name='CloudEon Tech Pvt Ltd.',
                slug='cloudeon',
                db_url=existing_db,
                plan='enterprise',
                admin_email='admin@hrms.com',
            )
            session.add(t)
            session.commit()
            print("[OK] Default tenant 'cloudeon' registered")
    except Exception as e:
        session.rollback()
        print(f"[WARN] Master DB seed: {e}")
    finally:
        MasterSession.remove()
