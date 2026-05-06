import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# On Vercel (serverless) filesystem is read-only except /tmp
_is_vercel = os.environ.get('VERCEL') == '1'
_has_pg = bool(os.environ.get('DATABASE_URL', ''))

UPLOAD_FOLDER    = '/tmp/uploads'    if _is_vercel else os.path.join(BASE_DIR, 'uploads')
GENERATED_FOLDER = '/tmp/generated'  if _is_vercel else os.path.join(BASE_DIR, 'generated')


def _build_db_uri():
    uri = os.environ.get('DATABASE_URL', f'sqlite:///{os.path.join(BASE_DIR, "hrms.db")}').strip()
    # Fix old-style Heroku/Supabase URLs
    if uri.startswith('postgres://'):
        uri = 'postgresql://' + uri[len('postgres://'):]
    return uri


def _engine_options(is_vercel=False, is_pg=False):
    """
    Vercel is serverless — each request is a fresh process (cold start).
    Use NullPool so SQLAlchemy does not maintain a connection pool.
    pgBouncer transaction mode requires no server-side prepared statements;
    psycopg2 disables them via the 'options' DSN parameter.
    """
    if is_vercel and is_pg:
        from sqlalchemy.pool import NullPool
        return {
            'poolclass': NullPool,
            'connect_args': {
                'connect_timeout': 10,
                'options': '-c statement_timeout=30000 -c plan_cache_mode=force_generic_plan',
            }
        }
    elif is_pg:
        return {
            'pool_pre_ping': True,
            'pool_size': 5,
            'max_overflow': 10,
            'pool_recycle': 300,
            'connect_args': {
                'connect_timeout': 10,
            }
        }
    else:
        # SQLite
        return {'pool_pre_ping': True}


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'hrms-secret-key-change-in-prod-2024')

    SQLALCHEMY_DATABASE_URI = _build_db_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options(is_vercel=_is_vercel, is_pg=_has_pg)

    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'jwt-hrms-secret-2024')
    JWT_EXPIRY_HOURS = 24
    JWT_EXPIRY = timedelta(hours=JWT_EXPIRY_HOURS)
    UPLOAD_FOLDER = UPLOAD_FOLDER
    GENERATED_FOLDER = GENERATED_FOLDER
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
    ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx'}
    COMPANY_NAME = os.environ.get('COMPANY_NAME', 'Acme Technologies Pvt. Ltd.')
    COMPANY_ADDRESS = os.environ.get('COMPANY_ADDRESS', 'Mumbai, Maharashtra, India')
    COMPANY_PAN = os.environ.get('COMPANY_PAN', 'AAACX1234X')
    COMPANY_TAN = os.environ.get('COMPANY_TAN', 'MUMX12345X')
    PROFESSIONAL_TAX_STATE = os.environ.get('PT_STATE', 'Maharashtra')


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
