"""
User management routes — admin-only CRUD for user accounts.
"""
import string
import random
from flask import Blueprint, request, jsonify
from models import db
from models.user import User
from models.employee import Employee
from middleware.auth import admin_required, login_required

users_bp = Blueprint('users', __name__)


def generate_password(length=10):
    """Generate a random password."""
    chars = string.ascii_letters + string.digits + '!@#$%'
    return ''.join(random.choice(chars) for _ in range(length))


@users_bp.route('', methods=['GET'])
@admin_required
def list_users():
    """List all users with employee info."""
    users = User.query.order_by(User.created_at.desc()).all()
    result = []
    for u in users:
        data = u.to_dict()
        if u.employee:
            data['employee_name'] = u.employee.full_name
            data['emp_code'] = u.employee.emp_code
            data['department'] = u.employee.department.name if u.employee.department else '-'
            data['designation'] = u.employee.designation or '-'
        else:
            data['employee_name'] = 'Admin'
            data['emp_code'] = '-'
            data['department'] = '-'
            data['designation'] = 'System Admin'
        result.append(data)
    return jsonify({'users': result}), 200


@users_bp.route('/<int:user_id>', methods=['GET'])
@admin_required
def get_user(user_id):
    u = User.query.get_or_404(user_id)
    data = u.to_dict()
    if u.employee:
        data['employee_name'] = u.employee.full_name
        data['emp_code'] = u.employee.emp_code
    return jsonify({'user': data}), 200


@users_bp.route('', methods=['POST'])
@admin_required
def create_user():
    """Create a new user account (optionally linked to an employee)."""
    data = request.get_json()
    email = data.get('email', '').strip().lower()
    if not email:
        return jsonify({'error': 'Email is required'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'Email already exists'}), 400

    password = data.get('password') or generate_password()
    role = data.get('role', 'employee')
    employee_id = data.get('employee_id')

    user = User(email=email, role=role, employee_id=employee_id)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return jsonify({
        'user': user.to_dict(),
        'credentials': {
            'email': email,
            'password': password
        },
        'message': f'User created. Password: {password}'
    }), 201


@users_bp.route('/<int:user_id>/reset-password', methods=['POST'])
@admin_required
def reset_password(user_id):
    """Reset user password. Admin can set or auto-generate."""
    u = User.query.get_or_404(user_id)
    data = request.get_json() or {}
    new_password = data.get('new_password') or generate_password()
    u.set_password(new_password)
    db.session.commit()
    return jsonify({
        'message': f'Password reset for {u.email}',
        'credentials': {
            'email': u.email,
            'password': new_password
        }
    }), 200


@users_bp.route('/<int:user_id>/toggle-active', methods=['POST'])
@admin_required
def toggle_active(user_id):
    """Enable or disable a user account."""
    u = User.query.get_or_404(user_id)
    u.is_active = not u.is_active
    db.session.commit()
    status = 'activated' if u.is_active else 'deactivated'
    return jsonify({'message': f'User {status}', 'user': u.to_dict()}), 200


@users_bp.route('/<int:user_id>/change-role', methods=['POST'])
@admin_required
def change_role(user_id):
    """Change user role."""
    u = User.query.get_or_404(user_id)
    data = request.get_json()
    new_role = data.get('role', 'employee')
    if new_role not in ('admin', 'employee'):
        return jsonify({'error': 'Role must be admin or employee'}), 400
    u.role = new_role
    db.session.commit()
    return jsonify({'message': f'Role changed to {new_role}', 'user': u.to_dict()}), 200


@users_bp.route('/<int:user_id>', methods=['DELETE'])
@admin_required
def delete_user(user_id):
    """Delete a user account (not the employee)."""
    u = User.query.get_or_404(user_id)
    if u.role == 'admin' and User.query.filter_by(role='admin', is_active=True).count() <= 1:
        return jsonify({'error': 'Cannot delete the last admin'}), 400
    db.session.delete(u)
    db.session.commit()
    return jsonify({'message': 'User deleted'}), 200


@users_bp.route('/unlinked-employees', methods=['GET'])
@admin_required
def unlinked_employees():
    """List employees without a user account."""
    linked_ids = [u.employee_id for u in User.query.filter(User.employee_id.isnot(None)).all()]
    emps = Employee.query.filter(~Employee.id.in_(linked_ids), Employee.is_active == True).all()
    return jsonify({
        'employees': [{'id': e.id, 'full_name': e.full_name, 'emp_code': e.emp_code,
                        'personal_email': e.personal_email} for e in emps]
    }), 200
