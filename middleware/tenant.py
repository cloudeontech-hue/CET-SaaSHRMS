"""
middleware/tenant.py
--------------------
Resolves the current tenant from the incoming request and binds
the appropriate SQLAlchemy engine to flask.g so that TenantSession
automatically routes all DB calls to the right tenant database.

Resolution order (first match wins):
  1. X-Tenant header          → local dev / API calls
  2. ?_tenant= query param    → local dev / browser testing
  3. Subdomain of Host        → production (acme.yourapp.com)
  4. No tenant                → super-admin routes, public endpoints

Engines are cached in-process (one per DB URL) so connection
overhead is paid only once per unique tenant DB.
"""

import os
from flask import g, request, jsonify
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

# ── Engine cache (slug → engine) ─────────────────────────────────────────
_engine_cache: dict = {}


def _get_engine(db_url: str):
    """Return a cached SQLAlchemy engine for the given DB URL."""
    if db_url not in _engine_cache:
        kwargs = {'poolclass': NullPool}
        if db_url.startswith('sqlite'):
            kwargs = {'connect_args': {'check_same_thread': False}}
        _engine_cache[db_url] = create_engine(db_url, **kwargs)
    return _engine_cache[db_url]


def _extract_slug(host: str) -> str | None:
    """Pull the subdomain from a Host header, e.g. 'acme.hrms.app' → 'acme'."""
    host = host.split(':')[0]  # strip port
    parts = host.split('.')
    # Need at least subdomain.domain.tld (3 parts)
    if len(parts) >= 3 and parts[0] not in ('www', 'app', 'api', 'localhost'):
        return parts[0]
    return None


def resolve_tenant():
    """
    Determine slug from request, look up in master DB,
    set g.tenant and g.tenant_engine.
    Returns the Tenant object or None.
    """
    from master_db import MasterSession, Tenant

    # 1. Explicit header (local dev / API)
    slug = request.headers.get('X-Tenant')

    # 2. Query param (browser local dev)
    if not slug:
        slug = request.args.get('_tenant')

    # 3. Subdomain (production)
    if not slug:
        slug = _extract_slug(request.host)

    if not slug:
        return None  # super-admin or public route

    # Cache hit in g (already resolved this request)
    if hasattr(g, 'tenant') and g.tenant and g.tenant.slug == slug:
        return g.tenant

    session = MasterSession()
    try:
        tenant = session.query(Tenant).filter_by(slug=slug, is_active=True).first()
    finally:
        MasterSession.remove()

    if not tenant:
        return None

    g.tenant = tenant
    g.tenant_engine = _get_engine(tenant.db_url)
    return tenant


def tenant_required(f):
    """
    Decorator — returns 404 if no valid tenant can be resolved.
    Use on routes that MUST have a tenant context.
    """
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not resolve_tenant():
            return jsonify({'error': 'Tenant not found'}), 404
        return f(*args, **kwargs)
    return decorated


def register_tenant_middleware(app):
    """
    Attach tenant resolution as a before_request hook.
    Called from create_app() in app.py.
    Super-admin and public routes are exempted automatically
    (they just get g.tenant = None).
    """
    @app.before_request
    def _resolve():
        # Skip static files
        if request.path.startswith('/static'):
            return
        resolve_tenant()

    @app.teardown_request
    def _cleanup(exc):
        # Ensure master DB sessions are always returned to pool
        try:
            from master_db import MasterSession
            MasterSession.remove()
        except Exception:
            pass
