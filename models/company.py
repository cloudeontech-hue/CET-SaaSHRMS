from datetime import datetime
from models import db


class CompanySettings(db.Model):
    __tablename__ = 'company_settings'

    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(200), default='Acme Technologies Pvt. Ltd.')
    company_address = db.Column(db.Text, default='Mumbai, Maharashtra, India')
    company_pan = db.Column(db.String(20), default='AAACX1234X')
    company_tan = db.Column(db.String(20), default='MUMX12345X')
    company_cin = db.Column(db.String(30), nullable=True)
    company_gstin = db.Column(db.String(20), nullable=True)
    company_email = db.Column(db.String(100), nullable=True)
    company_phone = db.Column(db.String(20), nullable=True)
    company_website = db.Column(db.String(200), nullable=True)
    logo_path = db.Column(db.String(255), nullable=True)
    signatory_name = db.Column(db.String(100), default='HR Department')
    signatory_designation = db.Column(db.String(100), default='Human Resources')
    signatory_signature_path = db.Column(db.String(255), nullable=True)
    stamp_path = db.Column(db.String(255), nullable=True)
    pt_state = db.Column(db.String(50), default='Maharashtra')
    payslip_template = db.Column(db.String(30), default='classic')
    # Payslip visibility toggles
    show_signature_on_payslip = db.Column(db.Boolean, default=True, nullable=False)
    show_stamp_on_payslip = db.Column(db.Boolean, default=True, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'company_name': self.company_name,
            'company_address': self.company_address,
            'company_pan': self.company_pan,
            'company_tan': self.company_tan,
            'company_cin': self.company_cin,
            'company_gstin': self.company_gstin,
            'company_email': self.company_email,
            'company_phone': self.company_phone,
            'company_website': self.company_website,
            'logo_path': self.logo_path,
            'signatory_name': self.signatory_name,
            'signatory_designation': self.signatory_designation,
            'signatory_signature_path': self.signatory_signature_path,
            'stamp_path': self.stamp_path,
            'pt_state': self.pt_state,
            'payslip_template': self.payslip_template or 'classic',
            'has_logo': bool(self.logo_path),
            'has_signature': bool(self.signatory_signature_path),
            'has_stamp': bool(self.stamp_path),
            'show_signature_on_payslip': self.show_signature_on_payslip if self.show_signature_on_payslip is not None else True,
            'show_stamp_on_payslip': self.show_stamp_on_payslip if self.show_stamp_on_payslip is not None else True,
        }
