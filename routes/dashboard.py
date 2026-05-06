from flask import Blueprint, request, jsonify
from datetime import datetime, date
from models import db
from models.employee import Employee
from models.payroll import Payslip, SalaryStructure
from models.document import Document
from models.attendance import Leave, AuditLog
from middleware.auth import admin_required, login_required
from sqlalchemy import func

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/stats', methods=['GET'])
@admin_required
def get_stats():
    total_employees = Employee.query.filter_by(is_active=True).count()
    new_this_month = Employee.query.filter(
        Employee.is_active == True,
        func.to_char(Employee.created_at, 'YYYY-MM') == datetime.now().strftime('%Y-%m')
    ).count()
    pending_docs = Document.query.filter_by(is_verified=False).count()
    pending_leaves = Leave.query.filter_by(status='pending').count()

    # Payroll this month
    now = datetime.now()
    payslips = Payslip.query.filter_by(month=now.month, year=now.year).all()
    total_payroll = sum(p.net_salary for p in payslips)
    payslips_generated = len(payslips)

    # Dept-wise count
    from models.department import Department
    dept_stats = db.session.query(
        Department.name,
        func.count(Employee.id)
    ).join(Employee, Employee.department_id == Department.id)\
     .filter(Employee.is_active == True)\
     .group_by(Department.name).all()

    return jsonify({
        'total_employees': total_employees,
        'new_this_month': new_this_month,
        'pending_docs': pending_docs,
        'pending_leaves': pending_leaves,
        'total_payroll_month': round(total_payroll),
        'payslips_generated': payslips_generated,
        'department_stats': [{'name': d[0], 'count': d[1]} for d in dept_stats],
        'month': now.strftime('%B %Y')
    }), 200


@dashboard_bp.route('/salary-report', methods=['GET'])
@admin_required
def salary_report():
    month = request.args.get('month', datetime.now().month, type=int)
    year = request.args.get('year', datetime.now().year, type=int)

    payslips = db.session.query(Payslip, Employee)\
        .join(Employee, Payslip.employee_id == Employee.id)\
        .filter(Payslip.month == month, Payslip.year == year).all()

    report = []
    for p, e in payslips:
        report.append({
            'payslip_id': p.id,
            'emp_code': e.emp_code,
            'name': e.full_name,
            'designation': e.designation,
            'department': e.department.name if e.department else '-',
            'gross': p.gross_earnings,
            'pf': p.pf_employee,
            'tds': p.tds,
            'pt': p.professional_tax,
            'total_deductions': p.total_deductions,
            'net': p.net_salary
        })

    total_gross = sum(r['gross'] for r in report)
    total_net = sum(r['net'] for r in report)
    total_tds = sum(r['tds'] for r in report)
    total_pf = sum(r['pf'] for r in report)

    return jsonify({
        'month': month, 'year': year,
        'report': report,
        'summary': {
            'total_gross': round(total_gross),
            'total_net': round(total_net),
            'total_tds': round(total_tds),
            'total_pf': round(total_pf),
            'employee_count': len(report)
        }
    }), 200


@dashboard_bp.route('/recent-activity', methods=['GET'])
@admin_required
def recent_activity():
    logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).limit(20).all()
    return jsonify({'activity': [l.to_dict() for l in logs]}), 200


@dashboard_bp.route('/leaves', methods=['GET'])
@admin_required
def list_leaves():
    status = request.args.get('status', 'pending')
    leaves = Leave.query.filter_by(status=status)\
                        .order_by(Leave.applied_at.desc()).limit(50).all()
    result = []
    for l in leaves:
        d = l.to_dict()
        d['employee_name'] = l.employee.full_name if l.employee else '-'
        d['emp_code'] = l.employee.emp_code if l.employee else '-'
        result.append(d)
    return jsonify({'leaves': result}), 200


@dashboard_bp.route('/leaves/<int:leave_id>/approve', methods=['PUT'])
@admin_required
def approve_leave(leave_id):
    leave = Leave.query.get_or_404(leave_id)
    data = request.get_json()
    leave.status = data.get('status', 'approved')
    leave.remarks = data.get('remarks', '')
    leave.approved_by = request.current_user.id
    leave.approved_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': f"Leave {leave.status}", 'leave': leave.to_dict()}), 200


@dashboard_bp.route('/leaves', methods=['POST'])
@login_required
def apply_leave():
    data = request.get_json()
    user = request.current_user
    if not user.employee_id:
        return jsonify({'error': 'No employee profile'}), 400
    leave = Leave(
        employee_id=user.employee_id,
        leave_type=data.get('leave_type', 'CL'),
        from_date=data.get('from_date'),
        to_date=data.get('to_date'),
        days=data.get('days', 1),
        reason=data.get('reason', '')
    )
    db.session.add(leave)
    db.session.commit()
    return jsonify({'message': 'Leave applied', 'leave': leave.to_dict()}), 201
