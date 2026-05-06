from datetime import datetime
from models import db


class SalaryStructure(db.Model):
    __tablename__ = 'salary_structures'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), unique=True, nullable=False)
    ctc_annual = db.Column(db.Float, nullable=False)
    variable_pct = db.Column(db.Float, default=0.0)

    # Monthly components
    basic = db.Column(db.Float, default=0.0)
    hra = db.Column(db.Float, default=0.0)
    special_allowance = db.Column(db.Float, default=0.0)
    conveyance = db.Column(db.Float, default=0.0)
    medical_allowance = db.Column(db.Float, default=0.0)
    lta = db.Column(db.Float, default=0.0)

    # Deductions (monthly)
    pf_employee = db.Column(db.Float, default=0.0)
    pf_employer = db.Column(db.Float, default=0.0)
    professional_tax = db.Column(db.Float, default=200.0)
    health_insurance = db.Column(db.Float, default=500.0)
    esic_employee = db.Column(db.Float, default=0.0)
    esic_employer = db.Column(db.Float, default=0.0)
    gratuity = db.Column(db.Float, default=0.0)
    tds_monthly = db.Column(db.Float, default=0.0)

    gross_monthly = db.Column(db.Float, default=0.0)
    net_monthly = db.Column(db.Float, default=0.0)

    effective_from = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'ctc_annual': self.ctc_annual,
            'variable_pct': self.variable_pct,
            'basic': self.basic,
            'hra': self.hra,
            'special_allowance': self.special_allowance,
            'conveyance': self.conveyance,
            'medical_allowance': self.medical_allowance,
            'lta': self.lta,
            'pf_employee': self.pf_employee,
            'pf_employer': self.pf_employer,
            'professional_tax': self.professional_tax,
            'health_insurance': self.health_insurance,
            'gratuity': self.gratuity,
            'tds_monthly': self.tds_monthly,
            'gross_monthly': self.gross_monthly,
            'net_monthly': self.net_monthly,
            'effective_from': self.effective_from.isoformat() if self.effective_from else None
        }


class Payslip(db.Model):
    __tablename__ = 'payslips'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    month = db.Column(db.Integer, nullable=False)   # 1-12
    year = db.Column(db.Integer, nullable=False)

    # Days
    working_days = db.Column(db.Integer, default=26)
    present_days = db.Column(db.Integer, default=26)
    paid_days = db.Column(db.Integer, default=26)
    leaves_taken = db.Column(db.Integer, default=0)
    lop_days = db.Column(db.Integer, default=0)  # Loss of Pay

    # Earnings
    basic = db.Column(db.Float, default=0.0)
    hra = db.Column(db.Float, default=0.0)
    special_allowance = db.Column(db.Float, default=0.0)
    conveyance = db.Column(db.Float, default=0.0)
    medical_allowance = db.Column(db.Float, default=0.0)
    lta = db.Column(db.Float, default=0.0)
    other_earnings = db.Column(db.Float, default=0.0)
    gross_earnings = db.Column(db.Float, default=0.0)

    # Deductions
    pf_employee = db.Column(db.Float, default=0.0)
    professional_tax = db.Column(db.Float, default=200.0)
    health_insurance = db.Column(db.Float, default=500.0)
    tds = db.Column(db.Float, default=0.0)
    other_deductions = db.Column(db.Float, default=0.0)
    total_deductions = db.Column(db.Float, default=0.0)

    net_salary = db.Column(db.Float, default=0.0)
    pdf_path = db.Column(db.String(255), nullable=True)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
    generated_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    __table_args__ = (db.UniqueConstraint('employee_id', 'month', 'year', name='unique_payslip'),)

    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'month': self.month,
            'year': self.year,
            'working_days': self.working_days,
            'present_days': self.present_days,
            'paid_days': self.paid_days,
            'lop_days': self.lop_days,
            'basic': self.basic,
            'hra': self.hra,
            'special_allowance': self.special_allowance,
            'conveyance': self.conveyance,
            'medical_allowance': self.medical_allowance,
            'other_earnings': self.other_earnings,
            'gross_earnings': self.gross_earnings,
            'pf_employee': self.pf_employee,
            'professional_tax': self.professional_tax,
            'health_insurance': self.health_insurance,
            'tds': self.tds,
            'other_deductions': self.other_deductions,
            'total_deductions': self.total_deductions,
            'net_salary': self.net_salary,
            'generated_at': self.generated_at.isoformat()
        }
