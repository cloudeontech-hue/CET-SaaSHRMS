import os
import sys
from dotenv import load_dotenv
load_dotenv()  # Load .env before anything else
from flask import Flask, jsonify, send_from_directory, make_response
from flask_cors import CORS
from flask_migrate import Migrate
from config import config
from models import db
from master_db import init_master_db
from middleware.tenant import register_tenant_middleware

migrate = Migrate()


def create_app(config_name='default'):
    app = Flask(__name__, static_folder='frontend', static_url_path='')
    app.config.from_object(config[config_name])

    # Ensure folders exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['GENERATED_FOLDER'], exist_ok=True)

    # Extensions
    db.init_app(app)
    migrate.init_app(app, db)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # Import all models so SQLAlchemy knows about them
    with app.app_context():
        from models.user import User
        from models.department import Department
        from models.employee import Employee, BankDetail
        from models.payroll import SalaryStructure, Payslip
        from models.document import Document
        from models.letter import LetterTemplate, GeneratedLetter
        from models.attendance import Leave, Attendance, AuditLog
        from models.company import CompanySettings

        # Register blueprints
        from routes.auth import auth_bp
        from routes.employees import employees_bp
        from routes.payroll import payroll_bp
        from routes.letters import letters_bp
        from routes.documents import documents_bp
        from routes.dashboard import dashboard_bp
        from routes.tax import tax_bp
        from routes.company import company_bp
        from routes.users import users_bp

        app.register_blueprint(auth_bp, url_prefix='/api/auth')
        app.register_blueprint(employees_bp, url_prefix='/api/employees')
        app.register_blueprint(payroll_bp, url_prefix='/api/payroll')
        app.register_blueprint(letters_bp, url_prefix='/api/letters')
        app.register_blueprint(documents_bp, url_prefix='/api/documents')
        app.register_blueprint(dashboard_bp, url_prefix='/api/dashboard')
        app.register_blueprint(tax_bp, url_prefix='/api/tax')
        app.register_blueprint(company_bp, url_prefix='/api/company')
        app.register_blueprint(users_bp, url_prefix='/api/users')

        # ── Super-admin blueprint (no tenant context needed) ──────
        from routes.superadmin import superadmin_bp
        app.register_blueprint(superadmin_bp, url_prefix='/api/superadmin')

        try:
            db.create_all()
            _run_migrations()
            _seed_initial_data(app)
        except Exception as e:
            print(f"[WARN] DB init: {e}")

        # ── Master DB (tenant registry) ───────────────────────────
        try:
            init_master_db()
        except Exception as e:
            print(f"[WARN] Master DB init: {e}")

    # ── Tenant middleware (runs before every request) ─────────────
    register_tenant_middleware(app)

    # Static assets — served with no-cache headers so Vercel CDN never caches them
    @app.route('/css/<path:filename>')
    def serve_css(filename):
        resp = make_response(send_from_directory('frontend/css', filename))
        resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        resp.headers['Pragma'] = 'no-cache'
        resp.headers['Expires'] = '0'
        return resp

    @app.route('/js/<path:filename>')
    def serve_js(filename):
        resp = make_response(send_from_directory('frontend/js', filename))
        resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        resp.headers['Pragma'] = 'no-cache'
        resp.headers['Expires'] = '0'
        return resp

    # Frontend HTML routes — never cache so updates are instant
    def _nocache(resp):
        resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        resp.headers['Pragma']  = 'no-cache'
        resp.headers['Expires'] = '0'
        return resp

    @app.route('/')
    def index():
        return _nocache(make_response(send_from_directory('frontend', 'index.html')))

    @app.route('/dashboard')
    def dashboard():
        return _nocache(make_response(send_from_directory('frontend', 'dashboard.html')))

    @app.route('/portal')
    def portal():
        return _nocache(make_response(send_from_directory('frontend', 'employee-portal.html')))

    @app.route('/superadmin')
    def superadmin():
        return _nocache(make_response(send_from_directory('frontend', 'superadmin.html')))

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({'error': 'Not found'}), 404

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({'error': 'Internal server error'}), 500

    return app


def _run_migrations():
    """Apply any ALTER TABLE migrations that db.create_all() cannot handle."""
    migrations = [
        # Add payslip visibility toggles (added 2026-04-15)
        "ALTER TABLE company_settings ADD COLUMN IF NOT EXISTS show_signature_on_payslip BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE company_settings ADD COLUMN IF NOT EXISTS show_stamp_on_payslip BOOLEAN NOT NULL DEFAULT TRUE",
        # Add PF Number field to employees (added 2026-04-17)
        "ALTER TABLE employees ADD COLUMN IF NOT EXISTS pf_number VARCHAR(22)",
    ]
    for sql in migrations:
        try:
            db.session.execute(db.text(sql))
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"[WARN] Migration skipped: {e}")
    print("[OK] Migrations applied")


def _seed_initial_data(app):
    """Seed admin user, departments, and letter templates on first run."""
    from models.user import User
    from models.department import Department
    from routes.letters import seed_templates

    # Admin user
    if not User.query.filter_by(role='admin').first():
        admin = User(email='admin@hrms.com', role='admin')
        admin.set_password('Admin@123')
        db.session.add(admin)
        print("[OK] Admin created: admin@hrms.com / Admin@123")

    # Default departments
    default_depts = ['Engineering', 'Human Resources', 'Finance', 'Sales',
                      'Marketing', 'Operations', 'Legal', 'Design']
    for dept_name in default_depts:
        if not Department.query.filter_by(name=dept_name).first():
            db.session.add(Department(name=dept_name))

    db.session.commit()

    # Letter templates
    seed_templates()
    print("[OK] Database seeded successfully")


# Module-level app instance for Vercel / WSGI servers
app = create_app(os.environ.get('FLASK_ENV', 'development'))

if __name__ == '__main__':
    print("[*] HRMS Server starting on http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)
