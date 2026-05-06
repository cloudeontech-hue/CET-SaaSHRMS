from datetime import datetime
from models import db


class Employee(db.Model):
    __tablename__ = 'employees'

    id = db.Column(db.Integer, primary_key=True)
    emp_code = db.Column(db.String(20), unique=True, nullable=False)

    # Personal Details
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    dob = db.Column(db.Date, nullable=True)
    gender = db.Column(db.String(10), nullable=True)
    mobile = db.Column(db.String(15), nullable=True)
    personal_email = db.Column(db.String(150), nullable=True)
    address = db.Column(db.Text, nullable=True)
    city = db.Column(db.String(50), nullable=True)
    state = db.Column(db.String(50), nullable=True)
    pincode = db.Column(db.String(10), nullable=True)
    nationality = db.Column(db.String(50), default='Indian')
    blood_group = db.Column(db.String(5), nullable=True)
    emergency_contact_name = db.Column(db.String(100), nullable=True)
    emergency_contact_phone = db.Column(db.String(15), nullable=True)
    photo_path = db.Column(db.String(255), nullable=True)

    # Employment Details
    doj = db.Column(db.Date, nullable=True)  # Date of Joining
    doe = db.Column(db.Date, nullable=True)  # Date of Exit
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    designation = db.Column(db.String(100), nullable=True)
    employment_type = db.Column(db.String(30), default='Full-Time')  # Full-Time, Part-Time, Contract
    work_location = db.Column(db.String(100), nullable=True)
    reporting_manager_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    is_metro = db.Column(db.Boolean, default=True)  # For HRA calculation

    # Identity
    pan = db.Column(db.String(10), nullable=True)
    aadhaar = db.Column(db.String(12), nullable=True)
    uan = db.Column(db.String(12), nullable=True)        # Universal Account Number (PF)
    pf_number = db.Column(db.String(22), nullable=True)  # PF Member ID / Account Number
    esic_number = db.Column(db.String(20), nullable=True)

    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    reporting_manager = db.relationship('Employee', remote_side=[id], foreign_keys=[reporting_manager_id])
    bank_details = db.relationship('BankDetail', backref='employee', uselist=False)
    salary_structure = db.relationship('SalaryStructure', backref='employee', uselist=False)
    payslips = db.relationship('Payslip', backref='employee', lazy='dynamic')
    documents = db.relationship('Document', backref='employee', lazy='dynamic')
    letters = db.relationship('GeneratedLetter', backref='employee', lazy='dynamic')
    leaves = db.relationship('Leave', backref='employee', lazy='dynamic')

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def to_dict(self, full=False):
        data = {
            'id': self.id,
            'emp_code': self.emp_code,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'full_name': self.full_name,
            'designation': self.designation,
            'department': self.department.name if self.department else None,
            'department_id': self.department_id,
            'doj': self.doj.isoformat() if self.doj else None,
            'employment_type': self.employment_type,
            'is_active': self.is_active,
            'photo_path': f'/api/employees/{self.id}/photo' if self.photo_path else None,
            'mobile': self.mobile,
            'personal_email': self.personal_email,
        }
        if full:
            data.update({
                'dob': self.dob.isoformat() if self.dob else None,
                'gender': self.gender,
                'address': self.address,
                'city': self.city,
                'state': self.state,
                'pincode': self.pincode,
                'blood_group': self.blood_group,
                'pan': self.pan,
                'aadhaar': self.aadhaar[-4:] if self.aadhaar else None,
                'uan': self.uan,
                'pf_number': self.pf_number,
                'work_location': self.work_location,
                'emergency_contact_name': self.emergency_contact_name,
                'emergency_contact_phone': self.emergency_contact_phone,
                'nationality': self.nationality,
                'doe': self.doe.isoformat() if self.doe else None,
                'is_metro': self.is_metro,
                'bank_details': self.bank_details.to_dict() if self.bank_details else None,
                'salary_structure': self.salary_structure.to_dict() if self.salary_structure else None,
            })
        return data


class BankDetail(db.Model):
    __tablename__ = 'bank_details'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), unique=True, nullable=False)
    bank_name = db.Column(db.String(100), nullable=False)
    account_number = db.Column(db.String(20), nullable=False)
    ifsc_code = db.Column(db.String(11), nullable=False)
    branch = db.Column(db.String(100), nullable=True)
    account_type = db.Column(db.String(20), default='Savings')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'bank_name': self.bank_name,
            'account_number': '*' * (len(self.account_number) - 4) + self.account_number[-4:],
            'ifsc_code': self.ifsc_code,
            'branch': self.branch,
            'account_type': self.account_type
        }
