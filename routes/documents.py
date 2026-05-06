import os
import uuid
from flask import Blueprint, request, jsonify, send_file, current_app
from models import db
from models.document import Document
from models.employee import Employee
from middleware.auth import login_required, admin_required
from werkzeug.utils import secure_filename

documents_bp = Blueprint('documents', __name__)

ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx'}

DOC_TYPES = ['id_proof', 'address_proof', 'education', 'offer_letter',
             'experience_letter', 'photo', 'bank_proof', 'other']


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@documents_bp.route('/upload', methods=['POST'])
@login_required
def upload_document():
    user = request.current_user
    employee_id = request.form.get('employee_id', type=int)
    doc_type = request.form.get('doc_type', 'other')
    description = request.form.get('description', '')

    if not employee_id:
        return jsonify({'error': 'employee_id required'}), 400
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    f = request.files['file']
    if not f.filename or not allowed_file(f.filename):
        return jsonify({'error': 'Invalid file type'}), 400

    emp = Employee.query.get_or_404(employee_id)
    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'documents', emp.emp_code)
    os.makedirs(folder, exist_ok=True)

    ext = f.filename.rsplit('.', 1)[1].lower()
    stored_name = f"{doc_type}_{uuid.uuid4().hex[:8]}.{ext}"
    file_path = os.path.join(folder, stored_name)
    f.save(file_path)

    doc = Document(
        employee_id=employee_id,
        doc_type=doc_type,
        original_filename=secure_filename(f.filename),
        stored_filename=stored_name,
        file_path=file_path,
        file_size=os.path.getsize(file_path),
        mime_type=f.content_type,
        description=description,
        uploaded_by=user.id
    )
    db.session.add(doc)
    db.session.commit()
    return jsonify({'document': doc.to_dict(), 'message': 'Document uploaded'}), 201


@documents_bp.route('/<int:employee_id>', methods=['GET'])
@login_required
def list_documents(employee_id):
    user = request.current_user
    if user.role != 'admin' and user.employee_id != employee_id:
        return jsonify({'error': 'Access denied'}), 403
    docs = Document.query.filter_by(employee_id=employee_id)\
                          .order_by(Document.uploaded_at.desc()).all()
    return jsonify({'documents': [d.to_dict() for d in docs]}), 200


@documents_bp.route('/<int:doc_id>/download', methods=['GET'])
@login_required
def download_document(doc_id):
    doc = Document.query.get_or_404(doc_id)
    user = request.current_user
    if user.role != 'admin' and user.employee_id != doc.employee_id:
        return jsonify({'error': 'Access denied'}), 403
    if not os.path.exists(doc.file_path):
        return jsonify({'error': 'File not found'}), 404
    return send_file(doc.file_path, as_attachment=True,
                     download_name=doc.original_filename)


@documents_bp.route('/<int:doc_id>/verify', methods=['PUT'])
@admin_required
def verify_document(doc_id):
    from datetime import datetime
    doc = Document.query.get_or_404(doc_id)
    doc.is_verified = True
    doc.verified_by = request.current_user.id
    doc.verified_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'message': 'Document verified', 'document': doc.to_dict()}), 200


@documents_bp.route('/<int:doc_id>', methods=['DELETE'])
@admin_required
def delete_document(doc_id):
    doc = Document.query.get_or_404(doc_id)
    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)
    db.session.delete(doc)
    db.session.commit()
    return jsonify({'message': 'Document deleted'}), 200
