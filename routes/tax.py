import os
from flask import Blueprint, request, jsonify, send_file, current_app
from models.employee import Employee
from models.payroll import Payslip
from middleware.auth import login_required, admin_required
from services.tax_calculator import compute_annual_tax_summary, get_financial_year_label
from services.pdf_generator import generate_form16_pdf
from datetime import datetime

tax_bp = Blueprint('tax', __name__)


def get_fy_months(fy_year):
    """Returns list of (month, year) for April fy_year to March fy_year+1."""
    months = []
    for m in range(4, 13):
        months.append((m, fy_year))
    for m in range(1, 4):
        months.append((m, fy_year + 1))
    return months


@tax_bp.route('/summary/<int:employee_id>', methods=['GET'])
@login_required
def tax_summary(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403

    fy_year = request.args.get('fy_year', datetime.now().year - 1 if datetime.now().month < 4 else datetime.now().year, type=int)
    months = get_fy_months(fy_year)

    payslips = []
    for month, year in months:
        p = Payslip.query.filter_by(employee_id=employee_id, month=month, year=year).first()
        if p:
            payslips.append(p)

    emp = Employee.query.get_or_404(employee_id)
    ss = emp.salary_structure

    if not payslips:
        return jsonify({'message': 'No payslips found for this FY', 'summary': {}}), 200

    summary = compute_annual_tax_summary(ss, payslips)
    summary['fy_label'] = get_financial_year_label(fy_year)
    summary['fy_year'] = fy_year
    summary['payslips_count'] = len(payslips)

    return jsonify({'tax_summary': summary}), 200


@tax_bp.route('/form16/<int:employee_id>', methods=['GET'])
@login_required
def generate_form16(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403

    fy_year = request.args.get('fy_year', datetime.now().year - 1 if datetime.now().month < 4 else datetime.now().year, type=int)
    months = get_fy_months(fy_year)

    emp = Employee.query.get_or_404(employee_id)
    payslips = []
    for month, year in months:
        p = Payslip.query.filter_by(employee_id=employee_id, month=month, year=year).first()
        if p:
            payslips.append(p)

    if not payslips:
        return jsonify({'error': 'No payslips for this financial year'}), 404

    summary = compute_annual_tax_summary(emp.salary_structure, payslips)
    fy_label = get_financial_year_label(fy_year)

    from models.company import CompanySettings
    company_settings = CompanySettings.query.first()
    c_name = (company_settings.company_name if company_settings else None) or current_app.config['COMPANY_NAME']
    c_pan = (company_settings.company_pan if company_settings else None) or current_app.config['COMPANY_PAN']
    c_tan = (company_settings.company_tan if company_settings else None) or current_app.config['COMPANY_TAN']

    gen_folder = os.path.join(current_app.config['GENERATED_FOLDER'], 'form16')
    os.makedirs(gen_folder, exist_ok=True)
    pdf_path = os.path.join(gen_folder, f"Form16_{emp.emp_code}_{fy_year}.pdf")

    generate_form16_pdf(
        emp, summary, fy_label, c_name, c_pan, c_tan, pdf_path,
        company_settings=company_settings
    )

    filename = f"Form16_{emp.emp_code}_{fy_label.replace(' ', '_')}.pdf"
    return send_file(pdf_path, as_attachment=True, download_name=filename)
