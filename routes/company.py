import os
import uuid
from flask import Blueprint, request, jsonify, send_file, current_app, redirect
from models import db
from models.company import CompanySettings
from middleware.auth import admin_required, login_required
from services.storage import upload_file, get_public_url, _use_supabase

company_bp = Blueprint('company', __name__)

CONTENT_TYPES = {'png': 'image/png', 'jpg': 'image/jpeg',
                 'jpeg': 'image/jpeg', 'svg': 'image/svg+xml'}


def get_settings():
    settings = CompanySettings.query.first()
    if not settings:
        settings = CompanySettings(
            company_name=current_app.config.get('COMPANY_NAME', 'Acme Technologies Pvt. Ltd.'),
            company_address=current_app.config.get('COMPANY_ADDRESS', 'Mumbai, Maharashtra, India'),
            company_pan=current_app.config.get('COMPANY_PAN', 'AAACX1234X'),
            company_tan=current_app.config.get('COMPANY_TAN', 'MUMX12345X'),
        )
        db.session.add(settings)
        db.session.commit()
    return settings


def _save_file(file_obj, asset_name):
    """Save uploaded file to Supabase Storage (if configured) or local disk."""
    ext = file_obj.filename.rsplit('.', 1)[1].lower() if '.' in file_obj.filename else 'png'
    file_bytes = file_obj.read()
    content_type = CONTENT_TYPES.get(ext, 'image/png')

    if _use_supabase():
        storage_key = f'company/{asset_name}.{ext}'
        url = upload_file(file_bytes, storage_key, content_type)
        return url
    else:
        folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'company')
        os.makedirs(folder, exist_ok=True)
        filename = f"{asset_name}_{uuid.uuid4().hex[:8]}.{ext}"
        path = os.path.join(folder, filename)
        with open(path, 'wb') as f:
            f.write(file_bytes)
        return path


def _delete_local_file(path):
    """Delete a local file if it exists and is not a URL."""
    if path and not path.startswith('http'):
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass


# ── PUBLIC branding (for login page — no auth) ─────────────────

@company_bp.route('/branding', methods=['GET'])
def get_public_branding():
    """Return company name and logo for the login page (no auth required)."""
    settings = get_settings()
    return jsonify({
        'company_name': settings.company_name or 'HRMS India',
        'has_logo': bool(settings.logo_path),
    }), 200


@company_bp.route('/logo-public', methods=['GET'])
def get_logo_public():
    """Serve company logo without auth (for login page)."""
    settings = get_settings()
    if not settings.logo_path:
        return jsonify({'error': 'No logo'}), 404
    if settings.logo_path.startswith('http'):
        return redirect(settings.logo_path)
    if os.path.exists(settings.logo_path):
        return send_file(settings.logo_path)
    return jsonify({'error': 'No logo'}), 404


# ── GET / PUT settings ──────────────────────────────────────────

@company_bp.route('', methods=['GET'])
@login_required
def get_company_settings():
    settings = get_settings()
    return jsonify({'settings': settings.to_dict()}), 200


@company_bp.route('', methods=['PUT'])
@admin_required
def update_company_settings():
    settings = get_settings()
    data = request.get_json()
    text_fields = ['company_name', 'company_address', 'company_pan', 'company_tan',
                   'company_cin', 'company_gstin', 'company_email', 'company_phone',
                   'company_website', 'signatory_name', 'signatory_designation', 'pt_state',
                   'payslip_template']
    for field in text_fields:
        if field in data:
            setattr(settings, field, data[field])
    # Boolean visibility toggles
    if 'show_signature_on_payslip' in data:
        settings.show_signature_on_payslip = bool(data['show_signature_on_payslip'])
    if 'show_stamp_on_payslip' in data:
        settings.show_stamp_on_payslip = bool(data['show_stamp_on_payslip'])
    db.session.commit()
    current_app.config['COMPANY_NAME']    = settings.company_name
    current_app.config['COMPANY_ADDRESS'] = settings.company_address
    return jsonify({'settings': settings.to_dict(), 'message': 'Settings updated'}), 200


# ── LOGO ────────────────────────────────────────────────────────

@company_bp.route('/logo', methods=['GET'])
@login_required
def get_logo():
    settings = get_settings()
    if not settings.logo_path:
        return jsonify({'error': 'No logo'}), 404
    if settings.logo_path.startswith('http'):
        return redirect(settings.logo_path)
    if os.path.exists(settings.logo_path):
        return send_file(settings.logo_path)
    return jsonify({'error': 'No logo'}), 404


@company_bp.route('/logo', methods=['POST'])
@admin_required
def upload_logo():
    if 'file' not in request.files:
        return jsonify({'error': 'No file'}), 400
    f = request.files['file']
    ext = f.filename.rsplit('.', 1)[1].lower() if '.' in f.filename else ''
    if ext not in CONTENT_TYPES:
        return jsonify({'error': 'Allowed: png, jpg, jpeg, svg'}), 400
    settings = get_settings()
    _delete_local_file(settings.logo_path)
    settings.logo_path = _save_file(f, 'logo')
    db.session.commit()
    return jsonify({'message': 'Logo uploaded', 'path': settings.logo_path}), 200


@company_bp.route('/logo', methods=['DELETE'])
@admin_required
def delete_logo():
    settings = get_settings()
    if not settings.logo_path:
        return jsonify({'error': 'No logo to delete'}), 404
    _delete_local_file(settings.logo_path)
    settings.logo_path = None
    db.session.commit()
    return jsonify({'message': 'Logo deleted'}), 200


# ── SIGNATURE ───────────────────────────────────────────────────

@company_bp.route('/signature', methods=['POST'])
@admin_required
def upload_signature():
    if 'file' not in request.files:
        return jsonify({'error': 'No file'}), 400
    f = request.files['file']
    ext = f.filename.rsplit('.', 1)[1].lower() if '.' in f.filename else ''
    if ext not in {'png', 'jpg', 'jpeg'}:
        return jsonify({'error': 'Allowed: png, jpg, jpeg'}), 400
    settings = get_settings()
    _delete_local_file(settings.signatory_signature_path)
    settings.signatory_signature_path = _save_file(f, 'signature')
    db.session.commit()
    return jsonify({'message': 'Signature uploaded'}), 200


@company_bp.route('/signature', methods=['DELETE'])
@admin_required
def delete_signature():
    settings = get_settings()
    if not settings.signatory_signature_path:
        return jsonify({'error': 'No signature to delete'}), 404
    _delete_local_file(settings.signatory_signature_path)
    settings.signatory_signature_path = None
    db.session.commit()
    return jsonify({'message': 'Signature deleted'}), 200


# ── STAMP ────────────────────────────────────────────────────────

@company_bp.route('/stamp', methods=['POST'])
@admin_required
def upload_stamp():
    if 'file' not in request.files:
        return jsonify({'error': 'No file'}), 400
    f = request.files['file']
    ext = f.filename.rsplit('.', 1)[1].lower() if '.' in f.filename else ''
    if ext not in {'png', 'jpg', 'jpeg'}:
        return jsonify({'error': 'Allowed: png, jpg, jpeg'}), 400
    settings = get_settings()
    _delete_local_file(settings.stamp_path)
    settings.stamp_path = _save_file(f, 'stamp')
    db.session.commit()
    return jsonify({'message': 'Stamp uploaded'}), 200


@company_bp.route('/stamp', methods=['DELETE'])
@admin_required
def delete_stamp():
    settings = get_settings()
    if not settings.stamp_path:
        return jsonify({'error': 'No stamp to delete'}), 404
    _delete_local_file(settings.stamp_path)
    settings.stamp_path = None
    db.session.commit()
    return jsonify({'message': 'Stamp deleted'}), 200
