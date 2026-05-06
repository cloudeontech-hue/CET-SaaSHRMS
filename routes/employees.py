import os
import io
import uuid
from datetime import date, datetime
from flask import Blueprint, request, jsonify, send_file, current_app
from sqlalchemy.orm import joinedload, subqueryload
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from models import db
from models.employee import Employee, BankDetail
from models.user import User
from models.department import Department
from middleware.auth import login_required, admin_required, self_or_admin
from werkzeug.utils import secure_filename


def parse_date(value):
    """Parse date string (YYYY-MM-DD) to Python date object, or return None."""
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None

employees_bp = Blueprint('employees', __name__)

ALLOWED_PHOTO = {'png', 'jpg', 'jpeg'}


def allowed_photo(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_PHOTO


def next_emp_code():
    last = Employee.query.order_by(Employee.id.desc()).first()
    num = (last.id + 1) if last else 1
    return f"EMP{num:04d}"


@employees_bp.route('', methods=['GET'])
@admin_required
def list_employees():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    search = request.args.get('search', '').strip()
    dept_id = request.args.get('department_id', type=int)
    status = request.args.get('status', 'active')

    # Use subqueryload (not joinedload) so paginate() count query is never skewed by JOIN duplicates
    q = Employee.query.options(subqueryload(Employee.department)).order_by(Employee.id.desc())
    if status == 'active':
        q = q.filter(Employee.is_active == True)
    elif status == 'inactive':
        q = q.filter(Employee.is_active == False)
    if dept_id:
        q = q.filter(Employee.department_id == dept_id)
    if search:
        q = q.filter(
            db.or_(
                Employee.first_name.ilike(f'%{search}%'),
                Employee.last_name.ilike(f'%{search}%'),
                Employee.emp_code.ilike(f'%{search}%'),
                Employee.designation.ilike(f'%{search}%')
            )
        )

    pagination = q.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        'employees': [e.to_dict() for e in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'page': page,
        'per_page': per_page
    }), 200


@employees_bp.route('', methods=['POST'])
@admin_required
def create_employee():
    data = request.get_json()
    required = ['first_name', 'last_name']
    for field in required:
        if not data.get(field):
            return jsonify({'error': f'{field} is required'}), 400

    emp = Employee(
        emp_code=next_emp_code(),
        first_name=data['first_name'].strip(),
        last_name=data['last_name'].strip(),
        dob=parse_date(data.get('dob')),
        gender=data.get('gender'),
        mobile=data.get('mobile'),
        personal_email=data.get('personal_email'),
        address=data.get('address'),
        city=data.get('city'),
        state=data.get('state'),
        pincode=data.get('pincode'),
        pan=data.get('pan', '').upper() or None,
        aadhaar=data.get('aadhaar'),
        uan=data.get('uan'),
        pf_number=data.get('pf_number'),
        doj=parse_date(data.get('doj')),
        department_id=data.get('department_id'),
        designation=data.get('designation'),
        employment_type=data.get('employment_type', 'Full-Time'),
        work_location=data.get('work_location'),
        is_metro=data.get('is_metro', True),
        blood_group=data.get('blood_group'),
        emergency_contact_name=data.get('emergency_contact_name'),
        emergency_contact_phone=data.get('emergency_contact_phone'),
        nationality=data.get('nationality', 'Indian')
    )
    db.session.add(emp)
    db.session.flush()

    # Bank Details
    bank = data.get('bank_details')
    if bank:
        bd = BankDetail(
            employee_id=emp.id,
            bank_name=bank.get('bank_name', ''),
            account_number=bank.get('account_number', ''),
            ifsc_code=bank.get('ifsc_code', ''),
            branch=bank.get('branch'),
            account_type=bank.get('account_type', 'Savings')
        )
        db.session.add(bd)

    # Create login account
    email = data.get('work_email') or data.get('personal_email')
    if email:
        existing = User.query.filter_by(email=email.lower()).first()
        if not existing:
            user = User(email=email.lower(), role='employee', employee_id=emp.id)
            user.set_password(data.get('password', 'Cloudeontech@7'))
            db.session.add(user)

    db.session.commit()
    return jsonify({'employee': emp.to_dict(full=True), 'message': 'Employee created'}), 201


@employees_bp.route('/<int:employee_id>', methods=['GET'])
@login_required
def get_employee(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    emp = Employee.query.get_or_404(employee_id)
    return jsonify({'employee': emp.to_dict(full=True)}), 200


@employees_bp.route('/<int:employee_id>', methods=['PUT'])
@login_required
def update_employee(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    emp = Employee.query.get_or_404(employee_id)
    data = request.get_json()

    # Fields employee can update themselves
    self_editable = ['mobile', 'personal_email', 'address', 'city', 'pincode',
                      'emergency_contact_name', 'emergency_contact_phone']
    # Fields only admin can change
    admin_only = ['first_name', 'last_name', 'dob', 'gender', 'blood_group', 'nationality',
                  'designation', 'department_id', 'doj', 'doe', 'employment_type',
                  'work_location', 'pan', 'aadhaar', 'uan', 'pf_number', 'is_active', 'is_metro']

    fields = admin_only + self_editable if user.role == 'admin' else self_editable
    for field in fields:
        if field in data:
            if field in ('doj', 'doe', 'dob'):
                setattr(emp, field, parse_date(data[field]))
            else:
                setattr(emp, field, data[field])

    # Bank details (admin only)
    if user.role == 'admin' and 'bank_details' in data:
        bank = data['bank_details']
        if emp.bank_details:
            for k, v in bank.items():
                setattr(emp.bank_details, k, v)
        else:
            bd = BankDetail(employee_id=emp.id, **bank)
            db.session.add(bd)

    db.session.commit()
    return jsonify({'employee': emp.to_dict(full=True), 'message': 'Updated'}), 200


@employees_bp.route('/<int:employee_id>', methods=['DELETE'])
@admin_required
def deactivate_employee(employee_id):
    emp = Employee.query.get_or_404(employee_id)
    emp.is_active = False
    if emp.user:
        emp.user.is_active = False
    db.session.commit()
    return jsonify({'message': 'Employee deactivated'}), 200


@employees_bp.route('/<int:employee_id>/photo', methods=['GET'])
@login_required
def get_photo(employee_id):
    emp = Employee.query.get_or_404(employee_id)
    if emp.photo_path and os.path.exists(emp.photo_path):
        return send_file(emp.photo_path)
    return jsonify({'error': 'No photo'}), 404


@employees_bp.route('/<int:employee_id>/photo', methods=['POST'])
@login_required
def upload_photo(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    emp = Employee.query.get_or_404(employee_id)
    if 'photo' not in request.files:
        return jsonify({'error': 'No file'}), 400
    f = request.files['photo']
    if not allowed_photo(f.filename):
        return jsonify({'error': 'Invalid file type'}), 400
    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'photos')
    os.makedirs(folder, exist_ok=True)
    filename = f"{emp.emp_code}_{uuid.uuid4().hex[:8]}.jpg"
    path = os.path.join(folder, filename)
    f.save(path)
    emp.photo_path = path
    db.session.commit()
    return jsonify({'message': 'Photo uploaded'}), 200


@employees_bp.route('/departments', methods=['GET'])
@login_required
def list_departments():
    depts = Department.query.filter_by(is_active=True).all()
    return jsonify({'departments': [d.to_dict() for d in depts]}), 200


@employees_bp.route('/departments', methods=['POST'])
@admin_required
def create_department():
    data = request.get_json()
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'Department name is required'}), 400
    if Department.query.filter_by(name=name).first():
        return jsonify({'error': f'Department "{name}" already exists'}), 409
    dept = Department(name=name, description=data.get('description'))
    db.session.add(dept)
    db.session.commit()
    return jsonify({'department': dept.to_dict()}), 201


@employees_bp.route('/departments/<int:dept_id>', methods=['DELETE'])
@admin_required
def delete_department(dept_id):
    dept = Department.query.get_or_404(dept_id)
    # Unassign employees from this department
    from models.employee import Employee
    Employee.query.filter_by(department_id=dept_id).update({'department_id': None})
    db.session.delete(dept)
    db.session.commit()
    return jsonify({'message': f'Department "{dept.name}" deleted'}), 200


# ── Export All Employees ──────────────────────────────────────
@employees_bp.route('/export', methods=['GET'])
@admin_required
def export_employees():
    """Export all employee details as a comprehensive Excel file."""
    status = request.args.get('status', 'all')

    q = Employee.query.options(
        joinedload(Employee.department),
        joinedload(Employee.bank_details),
        joinedload(Employee.salary_structure)
    ).order_by(Employee.id)

    if status == 'active':
        q = q.filter(Employee.is_active == True)
    elif status == 'inactive':
        q = q.filter(Employee.is_active == False)

    employees = q.all()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Employee Details'

    # ── Styles ───────────────────────────────────────────────
    header_fill  = PatternFill('solid', fgColor='1A56DB')
    section_fill = PatternFill('solid', fgColor='E8F0FE')
    header_font  = Font(bold=True, color='FFFFFF', size=10)
    section_font = Font(bold=True, color='1A56DB', size=9)
    normal_font  = Font(size=9)
    center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left_align   = Alignment(horizontal='left',   vertical='center', wrap_text=True)
    thin_border  = Border(
        left=Side(style='thin', color='D1D5DB'),
        right=Side(style='thin', color='D1D5DB'),
        top=Side(style='thin', color='D1D5DB'),
        bottom=Side(style='thin', color='D1D5DB')
    )

    # ── Column definitions: (header, width, field_getter) ────
    columns = [
        # Employment
        ('Emp Code',         12, lambda e: e.emp_code),
        ('First Name',       15, lambda e: e.first_name),
        ('Last Name',        15, lambda e: e.last_name),
        ('Department',       18, lambda e: e.department.name if e.department else ''),
        ('Designation',      20, lambda e: e.designation or ''),
        ('Employment Type',  15, lambda e: e.employment_type or ''),
        ('Work Location',    15, lambda e: e.work_location or ''),
        ('Date of Joining',  14, lambda e: e.doj.strftime('%d-%m-%Y') if e.doj else ''),
        ('Date of Exit',     14, lambda e: e.doe.strftime('%d-%m-%Y') if e.doe else ''),
        ('Status',           10, lambda e: 'Active' if e.is_active else 'Inactive'),
        # Personal
        ('Date of Birth',    14, lambda e: e.dob.strftime('%d-%m-%Y') if e.dob else ''),
        ('Gender',            9, lambda e: e.gender or ''),
        ('Mobile',           13, lambda e: e.mobile or ''),
        ('Personal Email',   25, lambda e: e.personal_email or ''),
        ('Address',          30, lambda e: e.address or ''),
        ('City',             12, lambda e: e.city or ''),
        ('State',            12, lambda e: e.state or ''),
        ('Pincode',           9, lambda e: e.pincode or ''),
        ('Blood Group',       9, lambda e: e.blood_group or ''),
        ('Nationality',      12, lambda e: e.nationality or ''),
        ('Metro City',        9, lambda e: 'Yes' if e.is_metro else 'No'),
        # Identity
        ('PAN',              13, lambda e: e.pan or ''),
        ('Aadhaar (Last 4)', 14, lambda e: e.aadhaar[-4:] if e.aadhaar else ''),
        ('UAN',              14, lambda e: e.uan or ''),
        # Emergency Contact
        ('Emergency Name',   18, lambda e: e.emergency_contact_name or ''),
        ('Emergency Phone',  14, lambda e: e.emergency_contact_phone or ''),
        # Bank Details
        ('Bank Name',        18, lambda e: e.bank_details.bank_name if e.bank_details else ''),
        ('Account Number',   18, lambda e: e.bank_details.account_number if e.bank_details else ''),
        ('IFSC Code',        13, lambda e: e.bank_details.ifsc_code if e.bank_details else ''),
        ('Branch',           18, lambda e: e.bank_details.branch if e.bank_details else ''),
        ('Account Type',     12, lambda e: e.bank_details.account_type if e.bank_details else ''),
        # Salary
        ('Annual CTC',       14, lambda e: e.salary_structure.ctc_annual if e.salary_structure else ''),
        ('Basic (Monthly)',  14, lambda e: e.salary_structure.basic if e.salary_structure else ''),
        ('HRA (Monthly)',    14, lambda e: e.salary_structure.hra if e.salary_structure else ''),
        ('Special Allowance',15, lambda e: e.salary_structure.special_allowance if e.salary_structure else ''),
        ('Conveyance',       13, lambda e: e.salary_structure.conveyance if e.salary_structure else ''),
        ('Medical Allow.',   13, lambda e: e.salary_structure.medical_allowance if e.salary_structure else ''),
        ('LTA',              12, lambda e: e.salary_structure.lta if e.salary_structure else ''),
        ('PF Employee',      13, lambda e: e.salary_structure.pf_employee if e.salary_structure else ''),
        ('PF Employer',      13, lambda e: e.salary_structure.pf_employer if e.salary_structure else ''),
        ('Prof. Tax',        12, lambda e: e.salary_structure.professional_tax if e.salary_structure else ''),
        ('Gross Monthly',    14, lambda e: e.salary_structure.gross_monthly if e.salary_structure else ''),
        ('Net Monthly',      14, lambda e: e.salary_structure.net_monthly if e.salary_structure else ''),
        ('TDS Monthly',      14, lambda e: e.salary_structure.tds_monthly if e.salary_structure else ''),
    ]

    # ── Section header row (row 1) ───────────────────────────
    sections = [
        ('EMPLOYMENT DETAILS', 1, 10),
        ('PERSONAL DETAILS',   11, 21),
        ('IDENTITY',           22, 24),
        ('EMERGENCY CONTACT',  25, 26),
        ('BANK DETAILS',       27, 31),
        ('SALARY STRUCTURE',   32, len(columns)),
    ]
    for label, col_start, col_end in sections:
        cell = ws.cell(row=1, column=col_start, value=label)
        cell.fill   = section_fill
        cell.font   = section_font
        cell.alignment = center_align
        cell.border = thin_border
        if col_end > col_start:
            ws.merge_cells(start_row=1, start_column=col_start,
                           end_row=1,   end_column=col_end)

    # ── Column header row (row 2) ────────────────────────────
    for col_idx, (header, width, _) in enumerate(columns, start=1):
        cell = ws.cell(row=2, column=col_idx, value=header)
        cell.fill      = header_fill
        cell.font      = header_font
        cell.alignment = center_align
        cell.border    = thin_border
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width

    ws.row_dimensions[1].height = 18
    ws.row_dimensions[2].height = 30
    ws.freeze_panes = 'A3'

    # ── Data rows ────────────────────────────────────────────
    for row_idx, emp in enumerate(employees, start=3):
        for col_idx, (_, _, getter) in enumerate(columns, start=1):
            try:
                value = getter(emp)
            except Exception:
                value = ''
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.font      = normal_font
            cell.alignment = left_align
            cell.border    = thin_border
            # Shade alternate rows
            if row_idx % 2 == 0:
                cell.fill = PatternFill('solid', fgColor='F8FAFC')

    # ── Auto-filter on header row ────────────────────────────
    ws.auto_filter.ref = f"A2:{openpyxl.utils.get_column_letter(len(columns))}2"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    today = datetime.now().strftime('%Y%m%d')
    filename = f'Employee_Details_{today}.xlsx'
    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )
