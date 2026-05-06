from datetime import datetime
from models import db


class LetterTemplate(db.Model):
    __tablename__ = 'letter_templates'

    id = db.Column(db.Integer, primary_key=True)
    letter_type = db.Column(db.String(50), nullable=False, unique=True)
    # Types: offer_letter, experience_letter, relieving_letter, residence_proof, salary_certificate
    title = db.Column(db.String(200), nullable=False)
    content_html = db.Column(db.Text, nullable=False)  # Jinja2-style template
    is_active = db.Column(db.Boolean, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'letter_type': self.letter_type,
            'title': self.title,
            'content_html': self.content_html,
            'is_active': self.is_active,
            'updated_at': self.updated_at.isoformat()
        }


class GeneratedLetter(db.Model):
    __tablename__ = 'generated_letters'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    template_id = db.Column(db.Integer, db.ForeignKey('letter_templates.id'), nullable=True)
    letter_type = db.Column(db.String(50), nullable=False)
    content_html = db.Column(db.Text, nullable=True)  # Rendered content
    pdf_path = db.Column(db.String(512), nullable=True)
    generated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
    reference_number = db.Column(db.String(50), nullable=True)

    template = db.relationship('LetterTemplate', backref='generated_letters')

    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'letter_type': self.letter_type,
            'reference_number': self.reference_number,
            'generated_at': self.generated_at.isoformat(),
            'download_url': f'/api/letters/{self.id}/download'
        }
