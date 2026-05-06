from flask import Blueprint, request, jsonify
from datetime import datetime
from models import db
from models.user import User
from middleware.auth import generate_token, login_required

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'error': 'Email and password required'}), 400

    user = User.query.filter_by(email=data['email'].lower().strip()).first()
    if not user or not user.check_password(data['password']):
        return jsonify({'error': 'Invalid credentials'}), 401
    if not user.is_active:
        return jsonify({'error': 'Account is deactivated'}), 403

    user.last_login = datetime.utcnow()
    db.session.commit()

    token = generate_token(user.id, user.role, user.employee_id)
    return jsonify({
        'token': token,
        'user': user.to_dict(),
        'message': f'Welcome back!'
    }), 200


@auth_bp.route('/me', methods=['GET'])
@login_required
def me():
    return jsonify({'user': request.current_user.to_dict()}), 200


@auth_bp.route('/change-password', methods=['POST'])
@login_required
def change_password():
    data = request.get_json()
    user = request.current_user
    if not user.check_password(data.get('current_password', '')):
        return jsonify({'error': 'Current password incorrect'}), 400
    new_pw = data.get('new_password', '')
    if len(new_pw) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    user.set_password(new_pw)
    db.session.commit()
    return jsonify({'message': 'Password changed successfully'}), 200
