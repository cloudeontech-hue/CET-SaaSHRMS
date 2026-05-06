from flask_sqlalchemy import SQLAlchemy
from flask_sqlalchemy.session import Session as _FSASession


class TenantSession(_FSASession):
    """
    Custom session that automatically routes all queries to the
    current request's tenant engine (stored in flask.g.tenant_engine).
    Falls back to the default engine for super-admin / public routes.
    """
    def get_bind(self, mapper=None, clause=None, **kw):
        try:
            from flask import g, has_request_context
            if has_request_context() and hasattr(g, 'tenant_engine'):
                return g.tenant_engine
        except Exception:
            pass
        return super().get_bind(mapper=mapper, clause=clause, **kw)


db = SQLAlchemy(session_options={'class_': TenantSession})
