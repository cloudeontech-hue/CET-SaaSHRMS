import jwt
import functools
from datetime import datetime
from flask import request, jsonify, current_app
from models.user import User


def generate_token(user_id, role, employee_id=None):
    payload = {
        'user_id': user_id,
        'role': role,
        'employee_id': employee_id,
        'iat': datetime.utcnow(),
        'exp': datetime.utcnow() + current_app.config['JWT_EXPIRY']
    }
    return jwt.encode(payload, current_app.config['JWT_SECRET_KEY'], algorithm='HS256')


def decode_token(token):
    return jwt.decode(token, current_app.config['JWT_SECRET_KEY'], algorithms=['HS256'])


def get_current_user():
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None, None
    token = auth_header.split(' ')[1]
    try:
        payload = decode_token(token)
        user = User.query.get(payload['user_id'])
        return user, payload
    except jwt.ExpiredSignatureError:
        return None, None
    except jwt.InvalidTokenError:
        return None, None


def login_required(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        user, payload = get_current_user()
        if not user or not user.is_active:
            return jsonify({'error': 'Authentication required'}), 401
        request.current_user = user
        request.token_payload = payload
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        user, payload = get_current_user()
        if not user or not user.is_active:
            return jsonify({'error': 'Authentication required'}), 401
        if user.role != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        request.current_user = user
        request.token_payload = payload
        return f(*args, **kwargs)
    return decorated


def self_or_admin(f):
    """Allows access if admin, or if employee is accessing their own data."""
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        user, payload = get_current_user()
        if not user or not user.is_active:
            return jsonify({'error': 'Authentication required'}), 401
        emp_id = kwargs.get('employee_id') or kwargs.get('emp_id')
        if user.role != 'admin' and str(user.employee_id) != str(emp_id):
            return jsonify({'error': 'Access denied'}), 403
        request.current_user = user
        request.token_payload = payload
        return f(*args, **kwargs)
    return decorated
