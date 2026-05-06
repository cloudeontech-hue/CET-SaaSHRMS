import os
import io
import csv
import calendar
from datetime import date, datetime


def _working_days(year, month):
    """Return the total number of days in the given month."""
    return calendar.monthrange(year, month)[1]
from flask import Blueprint, request, jsonify, send_file, current_app
import openpyxl
from openpyxl.styles import (PatternFill, Font, Alignment, Border, Side)
from models import db
from models.employee import Employee, BankDetail
from models.user import User
from models.department import Department
from models.payroll import SalaryStructure, Payslip
from middleware.auth import login_required, admin_required
from services.ctc_calculator import calculate_ctc
from services.pdf_generator import generate_payslip_pdf

payroll_bp = Blueprint('payroll', __name__)


@payroll_bp.route('/calculate-ctc', methods=['POST'])
@login_required
def calculate_ctc_api():
    data = request.get_json()
    ctc = data.get('ctc_annual', 0)
    variable_pct = data.get('variable_pct', 0)
    is_metro = data.get('is_metro', True)
    state = data.get('state', 'Maharashtra')
    if ctc <= 0:
        return jsonify({'error': 'CTC must be positive'}), 400
    result = calculate_ctc(ctc, variable_pct, is_metro, state)
    return jsonify({'salary_structure': result}), 200


@payroll_bp.route('/assign-salary/<int:employee_id>', methods=['POST'])
@admin_required
def assign_salary(employee_id):
    emp = Employee.query.get_or_404(employee_id)
    data = request.get_json()
    ctc = data.get('ctc_annual', 0)
    variable_pct = data.get('variable_pct', 0)
    components = data.get('components')  # edited breakdown from frontend

    ss = emp.salary_structure
    if not ss:
        ss = SalaryStructure(employee_id=emp.id)
        db.session.add(ss)

    if components:
        # Use directly edited values from the frontend recalculator
        def _f(k): return float(components.get(k) or 0)
        gross = _f('gross_monthly')
        net   = _f('net_monthly')
        ss.ctc_annual       = float(components.get('ctc_annual') or ctc or 0)
        ss.variable_pct     = float(components.get('variable_pct') or variable_pct or 0)
        ss.basic            = _f('basic')
        ss.hra              = _f('hra')
        ss.special_allowance= _f('special_allowance')
        ss.conveyance       = _f('conveyance')
        ss.medical_allowance= _f('medical_allowance')
        ss.lta              = _f('lta')
        ss.pf_employee      = _f('pf_employee')
        ss.pf_employer      = _f('pf_employer') or _f('pf_employee')
        ss.professional_tax = _f('professional_tax')
        ss.health_insurance = _f('health_insurance')
        ss.gratuity         = _f('gratuity')
        ss.tds_monthly      = _f('tds_monthly')
        ss.gross_monthly    = gross
        ss.net_monthly      = net
    else:
        if ctc <= 0:
            return jsonify({'error': 'CTC must be positive'}), 400
        calc = calculate_ctc(ctc, variable_pct, emp.is_metro,
                              current_app.config.get('PROFESSIONAL_TAX_STATE', 'Maharashtra'))
        ss.ctc_annual       = calc['ctc_annual']
        ss.variable_pct     = calc['variable_pct']
        ss.basic            = calc['basic']
        ss.hra              = calc['hra']
        ss.special_allowance= calc['special_allowance']
        ss.conveyance       = calc['conveyance']
        ss.medical_allowance= calc['medical_allowance']
        ss.lta              = calc['lta']
        ss.pf_employee      = calc['pf_employee']
        ss.pf_employer      = calc['pf_employer']
        ss.professional_tax = calc['professional_tax']
        ss.health_insurance = calc['health_insurance']
        ss.gratuity         = calc['gratuity']
        ss.tds_monthly      = calc['tds_monthly']
        ss.gross_monthly    = calc['gross_monthly']
        ss.net_monthly      = calc['net_monthly']

    ss.effective_from = date.today()

    db.session.commit()
    return jsonify({'salary_structure': ss.to_dict(), 'message': 'Salary assigned'}), 200


@payroll_bp.route('/generate-payslip', methods=['POST'])
@admin_required
def generate_payslip():
    data = request.get_json()
    employee_id = data.get('employee_id')
    month = data.get('month')
    year = data.get('year')
    present_days = data.get('present_days')

    if not all([employee_id, month, year]):
        return jsonify({'error': 'employee_id, month, year required'}), 400

    emp = Employee.query.get_or_404(employee_id)
    ss = emp.salary_structure
    if not ss:
        return jsonify({'error': 'No salary structure assigned'}), 400

    working_days = _working_days(year, month)
    if present_days is None:
        present_days = working_days
    lop_days = max(0, working_days - present_days)
    paid_days = present_days  # paid_days = present_days (after LOP)

    # Pro-rate if LOP
    factor = present_days / working_days if working_days > 0 else 1

    basic = round(ss.basic * factor)
    hra = round(ss.hra * factor)
    special = round(ss.special_allowance * factor)
    conveyance = round(ss.conveyance * factor)
    medical = round(ss.medical_allowance * factor)
    lta = round(ss.lta * factor)
    other = data.get('other_earnings', 0)
    gross = basic + hra + special + conveyance + medical + lta + other

    pf = round(ss.pf_employee * factor)
    pt = ss.professional_tax if ss.professional_tax else 200
    health_ins = 0
    tds = round(ss.tds_monthly)
    other_ded = data.get('other_deductions', 0)
    total_ded = pf + pt + health_ins + tds + other_ded
    net = gross - total_ded

    # Upsert payslip
    existing = Payslip.query.filter_by(employee_id=employee_id, month=month, year=year).first()
    if existing:
        payslip = existing
    else:
        payslip = Payslip(employee_id=employee_id, month=month, year=year)
        db.session.add(payslip)

    payslip.working_days = working_days
    payslip.present_days = present_days
    payslip.paid_days = paid_days
    payslip.lop_days = lop_days
    payslip.basic = basic
    payslip.hra = hra
    payslip.special_allowance = special
    payslip.conveyance = conveyance
    payslip.medical_allowance = medical
    payslip.lta = lta
    payslip.other_earnings = other
    payslip.gross_earnings = gross
    payslip.pf_employee = pf
    payslip.professional_tax = pt
    payslip.health_insurance = health_ins
    payslip.tds = tds
    payslip.other_deductions = other_ded
    payslip.total_deductions = total_ded
    payslip.net_salary = net
    payslip.generated_by = request.current_user.id
    db.session.flush()

    # Generate PDF
    from models.company import CompanySettings
    company_settings = CompanySettings.query.first()

    gen_folder = os.path.join(current_app.config['GENERATED_FOLDER'], 'payslips')
    os.makedirs(gen_folder, exist_ok=True)
    pdf_path = os.path.join(gen_folder, f"payslip_{emp.emp_code}_{year}_{month:02d}.pdf")

    c_name = (company_settings.company_name if company_settings else None) or current_app.config['COMPANY_NAME']
    c_addr = (company_settings.company_address if company_settings else None) or current_app.config['COMPANY_ADDRESS']

    generate_payslip_pdf(
        payslip, emp, c_name, c_addr, pdf_path,
        company_settings=company_settings
    )
    payslip.pdf_path = pdf_path
    db.session.commit()

    return jsonify({'payslip': payslip.to_dict(), 'message': 'Payslip generated'}), 200


@payroll_bp.route('/payslips/<int:employee_id>', methods=['GET'])
@login_required
def list_payslips(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    payslips = Payslip.query.filter_by(employee_id=employee_id)\
                            .order_by(Payslip.year.desc(), Payslip.month.desc()).all()
    return jsonify({'payslips': [p.to_dict() for p in payslips]}), 200


@payroll_bp.route('/all-payslips', methods=['GET'])
@admin_required
def list_all_payslips():
    """List all generated payslips, optionally filtered by employee_id."""
    employee_id = request.args.get('employee_id', type=int)
    q = Payslip.query.join(Employee, Payslip.employee_id == Employee.id)
    if employee_id:
        q = q.filter(Payslip.employee_id == employee_id)
    payslips = q.order_by(Payslip.year.desc(), Payslip.month.desc()).all()

    MONTH_NAMES = ['','January','February','March','April','May','June',
                   'July','August','September','October','November','December']
    result = []
    for p in payslips:
        emp = p.employee
        result.append({
            'payslip_id': p.id,
            'emp_code':   emp.emp_code,
            'name':       emp.full_name,
            'department': emp.department.name if emp.department else '—',
            'month':      p.month,
            'month_name': MONTH_NAMES[p.month] if 1 <= p.month <= 12 else str(p.month),
            'year':       p.year,
            'working_days': p.working_days,
            'present_days': p.present_days,
            'gross':      p.gross_earnings,
            'deductions': p.total_deductions,
            'net':        p.net_salary,
        })
    return jsonify({'payslips': result, 'total': len(result)}), 200


@payroll_bp.route('/payslips/<int:payslip_id>/download', methods=['GET'])
@login_required
def download_payslip(payslip_id):
    payslip = Payslip.query.get_or_404(payslip_id)
    user = request.current_user
    if user.role != 'admin' and user.employee_id != payslip.employee_id:
        return jsonify({'error': 'Access denied'}), 403

    emp = payslip.employee
    filename = f"Payslip_{emp.emp_code}_{payslip.year}_{payslip.month:02d}.pdf"

    # Regenerate PDF if not found (Vercel /tmp is ephemeral)
    if not payslip.pdf_path or not os.path.exists(payslip.pdf_path):
        from models.company import CompanySettings
        company_settings = CompanySettings.query.first()
        gen_folder = os.path.join(current_app.config['GENERATED_FOLDER'], 'payslips')
        os.makedirs(gen_folder, exist_ok=True)
        pdf_path = os.path.join(gen_folder, f"payslip_{emp.emp_code}_{payslip.year}_{payslip.month:02d}.pdf")
        c_name = (company_settings.company_name if company_settings else None) or current_app.config['COMPANY_NAME']
        c_addr = (company_settings.company_address if company_settings else None) or current_app.config['COMPANY_ADDRESS']
        generate_payslip_pdf(payslip, emp, c_name, c_addr, pdf_path, company_settings=company_settings)
        payslip.pdf_path = pdf_path
        db.session.commit()

    return send_file(payslip.pdf_path, as_attachment=True, download_name=filename)


@payroll_bp.route('/payslips/<int:payslip_id>', methods=['DELETE'])
@admin_required
def delete_payslip(payslip_id):
    payslip = Payslip.query.get_or_404(payslip_id)
    # Delete PDF file if it exists
    if payslip.pdf_path and os.path.exists(payslip.pdf_path):
        os.remove(payslip.pdf_path)
    db.session.delete(payslip)
    db.session.commit()
    return jsonify({'message': 'Payslip deleted'}), 200


@payroll_bp.route('/salary/<int:employee_id>', methods=['GET'])
@login_required
def get_salary(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    emp = Employee.query.get_or_404(employee_id)
    ss = emp.salary_structure
    if not ss:
        return jsonify({'error': 'No salary structure'}), 404
    return jsonify({'salary_structure': ss.to_dict()}), 200


@payroll_bp.route('/bulk-generate', methods=['POST'])
@admin_required
def bulk_generate():
    data = request.get_json()
    month = data.get('month')
    year = data.get('year')
    if not month or not year:
        return jsonify({'error': 'month and year required'}), 400

    from models.company import CompanySettings
    company_settings = CompanySettings.query.first()
    c_name = (company_settings.company_name if company_settings else None) or current_app.config['COMPANY_NAME']
    c_addr = (company_settings.company_address if company_settings else None) or current_app.config['COMPANY_ADDRESS']

    employees = Employee.query.filter_by(is_active=True).all()
    results = {'success': [], 'failed': []}

    for emp in employees:
        if not emp.salary_structure:
            results['failed'].append({'emp_code': emp.emp_code, 'reason': 'No salary structure'})
            continue
        try:
            ss = emp.salary_structure
            working_days = _working_days(year, month)
            gross = ss.gross_monthly
            pf = ss.pf_employee
            pt = 200  # Fixed
            health_ins = 0
            tds = ss.tds_monthly
            net = gross - pf - pt - health_ins - tds

            existing = Payslip.query.filter_by(employee_id=emp.id, month=month, year=year).first()
            if not existing:
                p = Payslip(
                    employee_id=emp.id, month=month, year=year,
                    working_days=working_days, present_days=working_days,
                    paid_days=working_days, lop_days=0,
                    basic=ss.basic, hra=ss.hra, special_allowance=ss.special_allowance,
                    conveyance=ss.conveyance, medical_allowance=ss.medical_allowance,
                    lta=ss.lta, gross_earnings=gross,
                    pf_employee=pf, professional_tax=pt,
                    health_insurance=health_ins,
                    tds=tds,
                    total_deductions=pf + pt + health_ins + tds, net_salary=net
                )
                db.session.add(p)
                db.session.flush()

                gen_folder = os.path.join(current_app.config['GENERATED_FOLDER'], 'payslips')
                os.makedirs(gen_folder, exist_ok=True)
                pdf_path = os.path.join(gen_folder, f"payslip_{emp.emp_code}_{year}_{month:02d}.pdf")
                generate_payslip_pdf(p, emp, c_name, c_addr, pdf_path,
                                     company_settings=company_settings)
                p.pdf_path = pdf_path
                results['success'].append(emp.emp_code)
        except Exception as e:
            results['failed'].append({'emp_code': emp.emp_code, 'reason': str(e)})

    db.session.commit()
    return jsonify({'results': results,
                    'message': f"Generated {len(results['success'])} payslips"}), 200


# ── Bulk Employee Upload (CSV) ───────────────────────────────
@payroll_bp.route('/bulk-upload-employees', methods=['POST'])
@admin_required
def bulk_upload_employees():
    """
    Upload employees via CSV file.
    Required columns: first_name, last_name
    Optional: dob, gender, mobile, personal_email, work_email, address, city, state,
              pincode, pan, aadhaar, uan, doj, department, designation,
              employment_type, work_location, is_metro, ctc_annual, variable_pct,
              bank_name, account_number, ifsc_code, branch, password
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No CSV file uploaded'}), 400

    file = request.files['file']
    if not file.filename.endswith('.csv'):
        return jsonify({'error': 'Only CSV files allowed'}), 400

    try:
        content = file.read().decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(content))

        results = {'created': [], 'failed': [], 'skipped': []}
        from routes.employees import parse_date

        for row_num, row in enumerate(reader, start=2):
            try:
                first_name = row.get('first_name', '').strip()
                last_name = row.get('last_name', '').strip()
                if not first_name or not last_name:
                    results['failed'].append({'row': row_num, 'reason': 'Missing name'})
                    continue

                # Check duplicate by email
                email = (row.get('work_email') or row.get('personal_email', '')).strip().lower()
                if email and User.query.filter_by(email=email).first():
                    results['skipped'].append({'row': row_num, 'name': f"{first_name} {last_name}",
                                               'reason': 'Email already exists'})
                    continue

                # Find or auto-create department
                dept_name = row.get('department', '').strip()
                dept = None
                if dept_name:
                    dept = Department.query.filter_by(name=dept_name).first()
                    if not dept:
                        dept = Department(name=dept_name)
                        db.session.add(dept)
                        db.session.flush()

                # Generate emp code
                last_emp = Employee.query.order_by(Employee.id.desc()).first()
                next_num = (last_emp.id + 1) if last_emp else 1
                emp_code = f"EMP{next_num:04d}"

                emp = Employee(
                    emp_code=emp_code,
                    first_name=first_name,
                    last_name=last_name,
                    dob=parse_date(row.get('dob')),
                    gender=row.get('gender', '').strip() or None,
                    mobile=row.get('mobile', '').strip() or None,
                    personal_email=row.get('personal_email', '').strip() or None,
                    address=row.get('address', '').strip() or None,
                    city=row.get('city', '').strip() or None,
                    state=row.get('state', '').strip() or None,
                    pincode=row.get('pincode', '').strip() or None,
                    pan=(row.get('pan', '').strip().upper()) or None,
                    aadhaar=row.get('aadhaar', '').strip() or None,
                    uan=row.get('uan', '').strip() or None,
                    doj=parse_date(row.get('doj')),
                    department_id=dept.id if dept else None,
                    designation=row.get('designation', '').strip() or None,
                    employment_type=row.get('employment_type', 'Full-Time').strip(),
                    work_location=row.get('work_location', '').strip() or None,
                    is_metro=row.get('is_metro', 'true').strip().lower() in ('true', '1', 'yes'),
                    nationality='Indian'
                )
                db.session.add(emp)
                db.session.flush()

                # Bank details
                bank_name = row.get('bank_name', '').strip()
                if bank_name:
                    bd = BankDetail(
                        employee_id=emp.id,
                        bank_name=bank_name,
                        account_number=row.get('account_number', '').strip(),
                        ifsc_code=row.get('ifsc_code', '').strip(),
                        branch=row.get('branch', '').strip(),
                        account_type='Savings'
                    )
                    db.session.add(bd)

                # User account
                if email:
                    user = User(email=email, role='employee', employee_id=emp.id)
                    user.set_password(row.get('password', 'Cloudeontech@7').strip())
                    db.session.add(user)

                # Salary structure if CTC provided
                ctc_str = row.get('ctc_annual', '').strip()
                if ctc_str:
                    try:
                        ctc_val = float(ctc_str)
                        var_pct = float(row.get('variable_pct', '0').strip() or 0)
                        calc = calculate_ctc(ctc_val, var_pct, emp.is_metro, 'Maharashtra')
                        ss = SalaryStructure(
                            employee_id=emp.id,
                            ctc_annual=calc['ctc_annual'], variable_pct=calc['variable_pct'],
                            basic=calc['basic'], hra=calc['hra'],
                            special_allowance=calc['special_allowance'],
                            conveyance=calc['conveyance'],
                            medical_allowance=calc['medical_allowance'],
                            lta=calc['lta'],
                            pf_employee=calc['pf_employee'], pf_employer=calc['pf_employer'],
                            professional_tax=calc['professional_tax'],
                            health_insurance=calc['health_insurance'],
                            gratuity=calc['gratuity'], tds_monthly=calc['tds_monthly'],
                            gross_monthly=calc['gross_monthly'], net_monthly=calc['net_monthly'],
                            effective_from=parse_date(row.get('doj')) or date.today()
                        )
                        db.session.add(ss)
                    except (ValueError, TypeError):
                        pass

                results['created'].append({'row': row_num, 'emp_code': emp_code,
                                            'name': f"{first_name} {last_name}"})

            except Exception as e:
                results['failed'].append({'row': row_num, 'reason': str(e)})

        db.session.commit()
        return jsonify({
            'message': f"Created {len(results['created'])} employees",
            'results': results
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'CSV processing error: {str(e)}'}), 500


@payroll_bp.route('/bulk-upload-template', methods=['GET'])
@login_required
def download_csv_template():
    """Download a CSV template for bulk employee upload."""
    headers = ['first_name', 'last_name', 'dob', 'gender', 'mobile', 'personal_email',
               'work_email', 'address', 'city', 'state', 'pincode', 'pan', 'aadhaar', 'uan',
               'doj', 'department', 'designation', 'employment_type', 'work_location',
               'is_metro', 'ctc_annual', 'variable_pct',
               'bank_name', 'account_number', 'ifsc_code', 'branch', 'password']
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    # Sample row
    writer.writerow(['Rahul', 'Mehta', '1992-06-15', 'Male', '9876543200',
                     'rahul.mehta@gmail.com', 'rahul@company.com',
                     '12 Park Street', 'Mumbai', 'Maharashtra', '400001',
                     'ABCPM1234A', '123456789012', '100123456789',
                     '2024-01-15', 'Engineering', 'Software Engineer', 'Full-Time',
                     'Mumbai', 'true', '1200000', '10',
                     'HDFC Bank', '50100123456789', 'HDFC0001234', 'Andheri', 'Cloudeontech@7'])
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        mimetype='text/csv',
        as_attachment=True,
        download_name='employee_upload_template.csv'
    )


# ── Excel Template Download ──────────────────────────────────
@payroll_bp.route('/bulk-upload-template-excel', methods=['GET'])
@login_required
def download_excel_template():
    """Download a formatted Excel template for bulk employee upload."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Employee Upload'

    # ── Styles ──────────────────────────────────────────────
    def fill(hex_col):
        return PatternFill('solid', fgColor=hex_col)

    def border():
        s = Side(style='thin', color='AAAAAA')
        return Border(left=s, right=s, top=s, bottom=s)

    header_fill   = fill('1A237E')   # dark blue  – section titles
    personal_fill = fill('E3F2FD')   # light blue – personal columns
    employ_fill   = fill('E8F5E9')   # light green – employment columns
    bank_fill     = fill('FFF8E1')   # light yellow – bank columns
    sample_fill   = fill('F5F5F5')   # grey – sample row

    title_font  = Font(name='Calibri', bold=True, color='FFFFFF', size=11)
    header_font = Font(name='Calibri', bold=True, size=10)
    note_font   = Font(name='Calibri', italic=True, color='666666', size=9)
    data_font   = Font(name='Calibri', size=10)
    center      = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left        = Alignment(horizontal='left',   vertical='center', wrap_text=True)

    # ── Row 1: Title ─────────────────────────────────────────
    ws.merge_cells('A1:AC1')
    ws['A1'] = 'Employee Bulk Upload Template  |  Fill all mandatory (*) fields  |  Do NOT change column headers'
    ws['A1'].font   = Font(name='Calibri', bold=True, color='1A237E', size=12)
    ws['A1'].fill   = fill('E8EAF6')
    ws['A1'].alignment = center
    ws.row_dimensions[1].height = 22

    # ── Row 2: Section labels ─────────────────────────────────
    sections = [
        ('A2', 'A2', '★ ID',                  '37474F', 'FFFFFF', 1),
        ('B2', 'E2', '★ PERSONAL DETAILS',    '1565C0', 'FFFFFF', 4),
        ('F2', 'N2', '★ PERSONAL DETAILS (cont.)', '1565C0', 'FFFFFF', 9),
        ('O2', 'U2', '★ EMPLOYMENT DETAILS',  '2E7D32', 'FFFFFF', 7),
        ('V2', 'Y2', '★ SALARY',              '6A1B9A', 'FFFFFF', 4),
        ('Z2', 'AC2','★ BANK DETAILS',         'E65100', 'FFFFFF', 4),
    ]
    for start, end, label, bg, fg, _ in sections:
        ws.merge_cells(f'{start}:{end}')
        cell = ws[start]
        cell.value     = label
        cell.font      = Font(name='Calibri', bold=True, color=fg, size=10)
        cell.fill      = PatternFill('solid', fgColor=bg)
        cell.alignment = center
    ws.row_dimensions[2].height = 18

    id_fill = fill('ECEFF1')   # light grey for Employee ID column

    # ── Row 3: Column headers ─────────────────────────────────
    columns = [
        # (col_letter, header, fill_obj, width, note)
        # ID
        ('A', 'Employee ID',         id_fill,       14, 'e.g. EMP0001 (optional)'),
        # Personal
        ('B', 'First Name *',        personal_fill, 16, ''),
        ('C', 'Last Name *',         personal_fill, 16, ''),
        ('D', 'Date of Birth',       personal_fill, 14, 'YYYY-MM-DD'),
        ('E', 'Gender',              personal_fill, 12, 'Male/Female/Other'),
        ('F', 'Mobile',              personal_fill, 14, '10-digit'),
        ('G', 'Personal Email',      personal_fill, 22, ''),
        ('H', 'Address',             personal_fill, 24, ''),
        ('I', 'City',                personal_fill, 14, ''),
        ('J', 'State',               personal_fill, 14, ''),
        ('K', 'Pincode',             personal_fill, 10, '6-digit'),
        ('L', 'PAN',                 personal_fill, 14, 'ABCDE1234F'),
        ('M', 'Aadhaar',             personal_fill, 16, '12-digit'),
        ('N', 'UAN',                 personal_fill, 14, '12-digit'),
        # Employment
        ('O', 'Date of Joining',     employ_fill,   14, 'YYYY-MM-DD'),
        ('P', 'Department',          employ_fill,   18, 'Exact dept name'),
        ('Q', 'Designation',         employ_fill,   18, ''),
        ('R', 'Work Email *',        employ_fill,   22, 'Used for login'),
        ('S', 'Employment Type',     employ_fill,   16, 'Full-Time/Part-Time/Contract'),
        ('T', 'Work Location',       employ_fill,   16, ''),
        ('U', 'Metro City?',         employ_fill,   12, 'true/false'),
        # Salary
        ('V', 'Annual CTC',          fill('F3E5F5'), 14, 'e.g. 600000'),
        ('W', 'Variable %',          fill('F3E5F5'), 12, '0-100'),
        ('X', 'PF Number',           fill('F3E5F5'), 16, ''),
        ('Y', 'Login Password',      fill('F3E5F5'), 16, 'Default: Cloudeontech@7'),
        # Bank
        ('Z', 'Bank Name',           bank_fill,     18, ''),
        ('AA','Account Number',      bank_fill,     18, ''),
        ('AB','IFSC Code',           bank_fill,     14, ''),
        ('AC','Branch',              bank_fill,     16, ''),
    ]

    ws.row_dimensions[3].height = 30
    ws.row_dimensions[4].height = 16

    for col_letter, header, col_fill, col_width, note in columns:
        hcell = ws[f'{col_letter}3']
        hcell.value     = header
        hcell.font      = header_font
        hcell.fill      = col_fill
        hcell.alignment = center
        hcell.border    = border()

        ncell = ws[f'{col_letter}4']
        ncell.value     = note
        ncell.font      = note_font
        ncell.fill      = col_fill
        ncell.alignment = center

        ws.column_dimensions[col_letter].width = col_width

    # ── Row 5: Sample data ────────────────────────────────────
    sample = [
        'EMP0001',
        'Rahul', 'Sharma', '1992-06-15', 'Male', '9876543200',
        'rahul.sharma@gmail.com', '12 MG Road', 'Mumbai', 'Maharashtra', '400001',
        'ABCRS1234A', '234567890123', '100567890123',
        '2024-01-15', 'Engineering', 'Software Engineer', 'rahul.sharma@company.com',
        'Full-Time', 'Mumbai', 'true',
        '720000', '10', 'PF/MH/123456', 'Cloudeontech@7',
        'HDFC Bank', '50100123456789', 'HDFC0001234', 'Andheri West',
    ]
    ws.row_dimensions[5].height = 16
    for idx, val in enumerate(sample):
        col_letter = columns[idx][0]
        cell = ws[f'{col_letter}5']
        cell.value     = val
        cell.font      = Font(name='Calibri', color='555555', size=10, italic=True)
        cell.fill      = sample_fill
        cell.alignment = left
        cell.border    = border()

    # ── Freeze panes below header ─────────────────────────────
    ws.freeze_panes = 'A5'

    # ── Save to buffer ────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='Employee_Upload_Template.xlsx'
    )


# ── Excel Bulk Upload ────────────────────────────────────────
@payroll_bp.route('/bulk-upload-employees-excel', methods=['POST'])
@admin_required
def bulk_upload_employees_excel():
    """Upload employees via Excel (.xlsx) file."""
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        return jsonify({'error': 'Only Excel (.xlsx) files allowed'}), 400

    try:
        wb = openpyxl.load_workbook(io.BytesIO(file.read()), data_only=True)
        ws = wb.active

        # Map header row (row 3) to column indices
        header_row = 3
        col_map = {}
        for cell in ws[header_row]:
            if cell.value:
                # Normalize header: strip *, spaces, lowercase
                key = str(cell.value).replace('*', '').strip().lower()
                col_map[key] = cell.column - 1  # 0-based index

        def get(row_vals, *keys):
            for k in keys:
                idx = col_map.get(k)
                if idx is not None and idx < len(row_vals):
                    v = row_vals[idx]
                    if v is not None:
                        return str(v).strip()
            return ''

        results = {'created': [], 'failed': [], 'skipped': []}
        from routes.employees import parse_date

        # Data starts at row 5 (row 4 is notes, row 5+ is data; sample is row 5)
        data_start = 5
        for row in ws.iter_rows(min_row=data_start, values_only=True):
            if not any(row):
                continue  # skip empty rows

            row_num = data_start
            data_start += 1

            try:
                first_name = get(row, 'first name')
                last_name  = get(row, 'last name')
                if not first_name or not last_name:
                    results['failed'].append({'row': row_num, 'reason': 'Missing first/last name'})
                    continue

                email = get(row, 'work email').lower() or get(row, 'personal email').lower()
                if email and User.query.filter_by(email=email).first():
                    results['skipped'].append({'row': row_num, 'name': f"{first_name} {last_name}",
                                               'reason': 'Email already exists'})
                    continue

                dept_name = get(row, 'department')
                dept = None
                if dept_name:
                    dept = Department.query.filter_by(name=dept_name).first()
                    if not dept:
                        dept = Department(name=dept_name)
                        db.session.add(dept)
                        db.session.flush()

                # Use Employee ID from sheet if provided, else auto-generate
                emp_code = get(row, 'employee id') or get(row, 'emp id') or get(row, 'employee code') or ''
                if emp_code:
                    emp_code = emp_code.upper().strip()
                    if Employee.query.filter_by(emp_code=emp_code).first():
                        results['skipped'].append({'row': row_num, 'name': f"{first_name} {last_name}",
                                                   'reason': f'Employee ID {emp_code} already exists'})
                        continue
                else:
                    # Auto-generate a unique emp_code — loop until we find one not in use
                    # (PostgreSQL sequences don't roll back, so id gaps exist after failed uploads)
                    last_emp = Employee.query.order_by(Employee.id.desc()).first()
                    next_num = (last_emp.id + 1) if last_emp else 1
                    emp_code = f"EMP{next_num:04d}"
                    while Employee.query.filter_by(emp_code=emp_code).first():
                        next_num += 1
                        emp_code = f"EMP{next_num:04d}"

                emp = Employee(
                    emp_code=emp_code,
                    first_name=first_name,
                    last_name=last_name,
                    dob=parse_date(get(row, 'date of birth')),
                    gender=get(row, 'gender') or None,
                    mobile=get(row, 'mobile') or None,
                    personal_email=get(row, 'personal email') or None,
                    address=get(row, 'address') or None,
                    city=get(row, 'city') or None,
                    state=get(row, 'state') or None,
                    pincode=get(row, 'pincode') or None,
                    pan=(get(row, 'pan').upper()) or None,
                    aadhaar=get(row, 'aadhaar') or None,
                    uan=get(row, 'uan') or get(row, 'pf number') or None,
                    doj=parse_date(get(row, 'date of joining')),
                    department_id=dept.id if dept else None,
                    designation=get(row, 'designation') or None,
                    employment_type=get(row, 'employment type') or 'Full-Time',
                    work_location=get(row, 'work location') or None,
                    is_metro=get(row, 'metro city?').lower() in ('true', '1', 'yes', 'y'),
                    nationality='Indian'
                )
                db.session.add(emp)
                db.session.flush()

                # Bank details
                bank_name = get(row, 'bank name')
                if bank_name:
                    db.session.add(BankDetail(
                        employee_id=emp.id,
                        bank_name=bank_name,
                        account_number=get(row, 'account number'),
                        ifsc_code=get(row, 'ifsc code'),
                        branch=get(row, 'branch'),
                        account_type='Savings'
                    ))

                # Login account — use work/personal email; fallback to emp_code@hrms.local
                login_email = email or f"{emp_code.lower()}@hrms.local"
                pwd = get(row, 'login password') or 'Cloudeontech@7'
                if not User.query.filter_by(email=login_email).first():
                    user_obj = User(email=login_email, role='employee', employee_id=emp.id)
                    user_obj.set_password(pwd)
                    db.session.add(user_obj)

                # Salary structure
                ctc_str = get(row, 'annual ctc')
                if ctc_str:
                    try:
                        ctc_val = float(ctc_str)
                        var_pct = float(get(row, 'variable %') or 0)
                        calc = calculate_ctc(ctc_val, var_pct, emp.is_metro, 'Maharashtra')
                        db.session.add(SalaryStructure(
                            employee_id=emp.id,
                            ctc_annual=calc['ctc_annual'], variable_pct=calc['variable_pct'],
                            basic=calc['basic'], hra=calc['hra'],
                            special_allowance=calc['special_allowance'],
                            conveyance=calc['conveyance'],
                            medical_allowance=calc['medical_allowance'],
                            lta=calc['lta'],
                            pf_employee=calc['pf_employee'], pf_employer=calc['pf_employer'],
                            professional_tax=calc['professional_tax'],
                            health_insurance=0,
                            gratuity=calc['gratuity'], tds_monthly=calc['tds_monthly'],
                            gross_monthly=calc['gross_monthly'], net_monthly=calc['net_monthly'],
                            effective_from=parse_date(get(row, 'date of joining')) or date.today()
                        ))
                    except (ValueError, TypeError):
                        pass

                db.session.commit()
                results['created'].append({'row': row_num, 'emp_code': emp_code,
                                            'name': f"{first_name} {last_name}",
                                            'login': login_email, 'password': pwd})
            except Exception as e:
                db.session.rollback()
                results['failed'].append({'row': row_num, 'reason': str(e)})
        return jsonify({
            'message': f"Created {len(results['created'])} employee(s)",
            'results': results
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Excel processing error: {str(e)}'}), 500
