import os
import uuid
import random
from flask import Blueprint, request, jsonify, send_file, current_app
from models import db
from models.letter import LetterTemplate, GeneratedLetter
from models.employee import Employee
from middleware.auth import login_required, admin_required
from services.letter_engine import DEFAULT_TEMPLATES, get_employee_context, render_template_content, get_offer_letter_date
from services.pdf_generator import generate_letter_pdf
from datetime import datetime

letters_bp = Blueprint('letters', __name__)


def seed_templates():
    """Seed default templates if not present."""
    for lt_type, lt_data in DEFAULT_TEMPLATES.items():
        existing = LetterTemplate.query.filter_by(letter_type=lt_type).first()
        if not existing:
            t = LetterTemplate(
                letter_type=lt_type,
                title=lt_data['title'],
                content_html=lt_data['content_html']
            )
            db.session.add(t)
    db.session.commit()


@letters_bp.route('/templates', methods=['GET'])
@login_required
def list_templates():
    templates = LetterTemplate.query.filter_by(is_active=True).all()
    return jsonify({'templates': [t.to_dict() for t in templates]}), 200


@letters_bp.route('/templates/<int:template_id>', methods=['GET'])
@login_required
def get_template(template_id):
    t = LetterTemplate.query.get_or_404(template_id)
    return jsonify({'template': t.to_dict()}), 200


@letters_bp.route('/templates/<int:template_id>', methods=['PUT'])
@admin_required
def update_template(template_id):
    t = LetterTemplate.query.get_or_404(template_id)
    data = request.get_json()
    if 'content_html' in data:
        t.content_html = data['content_html']
    if 'title' in data:
        t.title = data['title']
    db.session.commit()
    return jsonify({'template': t.to_dict(), 'message': 'Template updated'}), 200


@letters_bp.route('/generate', methods=['POST'])
@admin_required
def generate_letter():
    data = request.get_json()
    employee_id = data.get('employee_id')
    letter_type = data.get('letter_type')
    if not employee_id or not letter_type:
        return jsonify({'error': 'employee_id and letter_type required'}), 400

    emp = Employee.query.get_or_404(employee_id)
    template = LetterTemplate.query.filter_by(letter_type=letter_type, is_active=True).first()
    if not template:
        return jsonify({'error': f'Template for {letter_type} not found'}), 404

    # Get company signatory from settings
    from models.company import CompanySettings
    company_settings = CompanySettings.query.first()
    signatory_name = company_settings.signatory_name if company_settings else 'HR Department'
    signatory_desig = company_settings.signatory_designation if company_settings else 'Human Resources'

    # Build context — use company settings from DB
    c_name = (company_settings.company_name if company_settings else None) or current_app.config['COMPANY_NAME']
    c_addr = (company_settings.company_address if company_settings else None) or current_app.config['COMPANY_ADDRESS']

    context = get_employee_context(emp, c_name, c_addr,
                                    signatory_name=signatory_name,
                                    signatory_designation=signatory_desig)

    # Hike letter — build prev/new salary comparison
    if letter_type == 'hike_letter':
        ss = emp.salary_structure
        if not ss:
            return jsonify({'error': 'No salary structure to compare'}), 400
        new_ctc = data.get('new_ctc')
        if not new_ctc:
            return jsonify({'error': 'new_ctc required for hike letter'}), 400
        from services.ctc_calculator import calculate_ctc as calc_ctc
        new_calc = calc_ctc(float(new_ctc), ss.variable_pct, emp.is_metro, 'Maharashtra')
        hike_pct = round((float(new_ctc) - ss.ctc_annual) / ss.ctc_annual * 100, 1)
        context.update({
            'prev_ctc': f"{ss.ctc_annual:,.0f}",
            'new_ctc': f"{float(new_ctc):,.0f}",
            'prev_basic': f"{ss.basic:,.0f}",
            'new_basic': f"{new_calc['basic']:,.0f}",
            'prev_hra': f"{ss.hra:,.0f}",
            'new_hra': f"{new_calc['hra']:,.0f}",
            'prev_special': f"{ss.special_allowance:,.0f}",
            'new_special': f"{new_calc['special_allowance']:,.0f}",
            'prev_gross': f"{ss.gross_monthly:,.0f}",
            'new_gross': f"{new_calc['gross_monthly']:,.0f}",
            'prev_net': f"{ss.net_monthly:,.0f}",
            'new_net': f"{new_calc['net_monthly']:,.0f}",
            'hike_pct': str(hike_pct),
            'effective_date': data.get('effective_date', context['date']),
        })

    # Offer letter: issued date = 1 month before DOJ, adjusted to nearest working day
    issued_date = None
    if letter_type == 'offer_letter' and emp.doj:
        try:
            offer_date = get_offer_letter_date(emp.doj)
            context['date'] = offer_date.strftime('%d %B %Y')
            issued_date = offer_date
        except Exception:
            pass  # fallback to today if anything goes wrong

    # Override with custom data if provided
    if data.get('custom_fields'):
        context.update(data['custom_fields'])

    # Ref format: CET/HR/DDMMYYYY## (## = 2-digit sequential random number)
    ref_date = issued_date if issued_date else datetime.now().date()
    ref_date_str = ref_date.strftime('%d%m%Y')
    seq_num = random.randint(10, 99)
    ref_num = f"CET/HR/{ref_date_str}{seq_num}"
    context['reference_number'] = ref_num

    rendered = render_template_content(template.content_html, context)

    # Generate PDF
    gen_folder = os.path.join(current_app.config['GENERATED_FOLDER'], 'letters')
    os.makedirs(gen_folder, exist_ok=True)
    filename = f"{letter_type}_{emp.emp_code}_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
    pdf_path = os.path.join(gen_folder, filename)

    generate_letter_pdf(rendered, letter_type, ref_num,
                         emp.full_name, c_name, pdf_path,
                         company_settings=company_settings,
                         issued_date=issued_date)

    letter = GeneratedLetter(
        employee_id=emp.id,
        template_id=template.id,
        letter_type=letter_type,
        content_html=rendered,
        pdf_path=pdf_path,
        generated_by=request.current_user.id,
        reference_number=ref_num
    )
    db.session.add(letter)
    db.session.commit()

    return jsonify({'letter': letter.to_dict(), 'message': 'Letter generated'}), 201


@letters_bp.route('/<int:employee_id>', methods=['GET'])
@login_required
def list_employee_letters(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    letters = GeneratedLetter.query.filter_by(employee_id=employee_id)\
                                    .order_by(GeneratedLetter.generated_at.desc()).all()
    return jsonify({'letters': [l.to_dict() for l in letters]}), 200


@letters_bp.route('/<int:letter_id>/download', methods=['GET'])
@login_required
def download_letter(letter_id):
    letter = GeneratedLetter.query.get_or_404(letter_id)
    user = request.current_user
    if user.role != 'admin' and user.employee_id != letter.employee_id:
        return jsonify({'error': 'Access denied'}), 403
    emp = Employee.query.get(letter.employee_id)
    emp_code = emp.emp_code if emp else 'unknown'
    filename = f"{letter.letter_type}_{emp_code}_{letter.reference_number.replace('/', '_')}.pdf"

    # Regenerate PDF if not found (Vercel /tmp is ephemeral)
    if not letter.pdf_path or not os.path.exists(letter.pdf_path):
        from models.company import CompanySettings
        company_settings = CompanySettings.query.first()
        c_name = (company_settings.company_name if company_settings else None) or current_app.config['COMPANY_NAME']
        gen_folder = os.path.join(current_app.config['GENERATED_FOLDER'], 'letters')
        os.makedirs(gen_folder, exist_ok=True)
        pdf_path = os.path.join(gen_folder, f"{letter.letter_type}_{emp_code}_{letter.reference_number.replace('/', '_')}.pdf")
        generate_letter_pdf(letter.content_html, letter.letter_type, letter.reference_number,
                             emp.full_name if emp else '', c_name, pdf_path,
                             company_settings=company_settings)
        letter.pdf_path = pdf_path
        db.session.commit()

    return send_file(letter.pdf_path, as_attachment=True, download_name=filename)
