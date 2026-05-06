"""
routes/superadmin.py
--------------------
Super-admin API — manages the tenant registry.
All routes are prefixed /api/superadmin/ and require a
super-admin JWT (issued by /api/superadmin/login).

Endpoints:
  POST   /api/superadmin/login          → JWT
  GET    /api/superadmin/tenants        → list all tenants
  POST   /api/superadmin/tenants        → provision new tenant
  PATCH  /api/superadmin/tenants/<slug> → update is_active / plan
  DELETE /api/superadmin/tenants/<slug> → soft-delete (is_active=False)
"""

import jwt
import os
from datetime import datetime, timedelta
from functools import wraps
from flask import Blueprint, request, jsonify, current_app

superadmin_bp = Blueprint('superadmin', __name__)

_SECRET = os.environ.get('SECRET_KEY', 'hrms-secret-key')
_ALGO   = 'HS256'


# ── Auth helpers ─────────────────────────────────────────────────────────

def _issue_sa_token(sa_id: int) -> str:
    payload = {
        'sub': sa_id,
        'role': 'superadmin',
        'exp': datetime.utcnow() + timedelta(hours=12),
    }
    return jwt.encode(payload, _SECRET, algorithm=_ALGO)


def sa_required(f):
    """Decorator: validates super-admin JWT."""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get('Authorization', '')
        if not auth.startswith('Bearer '):
            return jsonify({'error': 'Unauthorized'}), 401
        try:
            payload = jwt.decode(auth[7:], _SECRET, algorithms=[_ALGO])
            if payload.get('role') != 'superadmin':
                raise ValueError
            request.sa_id = payload['sub']
        except Exception:
            return jsonify({'error': 'Invalid or expired token'}), 401
        return f(*args, **kwargs)
    return decorated


# ── Routes ───────────────────────────────────────────────────────────────

@superadmin_bp.route('/login', methods=['POST'])
def sa_login():
    from master_db import MasterSession, SuperAdmin
    data = request.get_json() or {}
    session = MasterSession()
    try:
        sa = session.query(SuperAdmin).filter_by(email=data.get('email')).first()
        if not sa or not sa.check_password(data.get('password', '')):
            return jsonify({'error': 'Invalid credentials'}), 401
        token = _issue_sa_token(sa.id)
        return jsonify({'token': token, 'email': sa.email}), 200
    finally:
        MasterSession.remove()


@superadmin_bp.route('/tenants', methods=['GET'])
@sa_required
def list_tenants():
    from master_db import MasterSession, Tenant
    session = MasterSession()
    try:
        tenants = session.query(Tenant).order_by(Tenant.created_at.desc()).all()
        return jsonify({'tenants': [t.to_dict() for t in tenants]}), 200
    finally:
        MasterSession.remove()


@superadmin_bp.route('/tenants', methods=['POST'])
@sa_required
def create_tenant():
    from services.provisioner import provision_tenant
    data = request.get_json() or {}
    required = ['name', 'slug', 'admin_email', 'admin_password']
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({'error': f"Missing fields: {', '.join(missing)}"}), 400

    # Normalize inputs
    slug = data['slug'].lower().strip()
    data['admin_email'] = data['admin_email'].lower().strip()
    import re
    if not re.match(r'^[a-z0-9][a-z0-9\-]{1,38}[a-z0-9]$', slug):
        return jsonify({'error': 'Slug must be 3–40 lowercase alphanumeric / hyphen chars'}), 400

    try:
        tenant = provision_tenant(
            name=data['name'],
            slug=slug,
            admin_email=data['admin_email'],
            admin_password=data['admin_password'],
            plan=data.get('plan', 'starter'),
            db_url=data.get('db_url') or None,
        )
        return jsonify({'tenant': tenant, 'message': 'Tenant provisioned'}), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@superadmin_bp.route('/tenants/<slug>', methods=['PATCH'])
@sa_required
def update_tenant(slug):
    from master_db import MasterSession, Tenant
    session = MasterSession()
    try:
        tenant = session.query(Tenant).filter_by(slug=slug).first()
        if not tenant:
            return jsonify({'error': 'Tenant not found'}), 404
        data = request.get_json() or {}
        if 'is_active' in data:
            tenant.is_active = bool(data['is_active'])
        if 'plan' in data:
            tenant.plan = data['plan']
        if 'name' in data:
            tenant.name = data['name']
        if 'admin_email' in data and data['admin_email']:
            tenant.admin_email = data['admin_email'].lower().strip()
        if 'db_url' in data and data['db_url']:
            tenant.db_url = data['db_url']
        session.commit()
        return jsonify({'tenant': tenant.to_dict(), 'message': 'Updated'}), 200
    finally:
        MasterSession.remove()


@superadmin_bp.route('/tenants/<slug>/reset-password', methods=['POST'])
@sa_required
def reset_tenant_admin_password(slug):
    """Reset the admin user password inside a tenant's database."""
    from master_db import MasterSession, Tenant
    from sqlalchemy import create_engine, text
    from werkzeug.security import generate_password_hash
    import bcrypt

    data = request.get_json() or {}
    new_password = data.get('new_password', '').strip()
    admin_email  = data.get('admin_email', '').lower().strip()

    if not new_password or len(new_password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    if not admin_email:
        return jsonify({'error': 'Admin email is required'}), 400

    session = MasterSession()
    try:
        tenant = session.query(Tenant).filter_by(slug=slug).first()
        if not tenant:
            return jsonify({'error': 'Tenant not found'}), 404

        db_url = tenant.db_url
        connect_args = {'check_same_thread': False} if db_url.startswith('sqlite') else {}
        engine = create_engine(db_url, connect_args=connect_args)

        # Use bcrypt to match the app's password hashing
        hashed = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

        with engine.connect() as conn:
            result = conn.execute(
                text("UPDATE users SET password_hash=:hash WHERE email=:email AND role='admin'"),
                {'hash': hashed, 'email': admin_email}
            )
            conn.commit()
            if result.rowcount == 0:
                return jsonify({'error': f'No admin user found with email {admin_email}'}), 404

        return jsonify({'message': f'Password reset successfully for {admin_email}'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        MasterSession.remove()


@superadmin_bp.route('/tenants/<slug>', methods=['DELETE'])
@sa_required
def deactivate_tenant(slug):
    from master_db import MasterSession, Tenant
    session = MasterSession()
    try:
        tenant = session.query(Tenant).filter_by(slug=slug).first()
        if not tenant:
            return jsonify({'error': 'Tenant not found'}), 404
        tenant.is_active = False
        session.commit()
        return jsonify({'message': f"Tenant '{slug}' deactivated"}), 200
    finally:
        MasterSession.remove()


@superadmin_bp.route('/change-password', methods=['POST'])
@sa_required
def sa_change_password():
    from master_db import MasterSession, SuperAdmin
    data = request.get_json() or {}
    session = MasterSession()
    try:
        sa = session.query(SuperAdmin).filter_by(id=request.sa_id).first()
        if not sa or not sa.check_password(data.get('current_password', '')):
            return jsonify({'error': 'Current password incorrect'}), 400
        sa.set_password(data['new_password'])
        session.commit()
        return jsonify({'message': 'Password updated'}), 200
    finally:
        MasterSession.remove()
