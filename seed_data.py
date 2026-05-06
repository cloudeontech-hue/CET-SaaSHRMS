"""
Seed script — populates database with 10 sample Indian employees,
assigns salary structures, and generates sample payslips.
Run: python seed_data.py
"""
import os
import sys
from datetime import date

# Ensure app context
sys.path.insert(0, os.path.dirname(__file__))

from app import create_app
from models import db
from models.user import User
from models.employee import Employee, BankDetail
from models.department import Department
from models.payroll import SalaryStructure, Payslip
from services.ctc_calculator import calculate_ctc
from services.pdf_generator import generate_payslip_pdf

app = create_app('default')

SAMPLE_EMPLOYEES = [
    {
        'first_name': 'Rajesh', 'last_name': 'Sharma',
        'dob': date(1990, 5, 15), 'gender': 'Male',
        'mobile': '9876543210', 'personal_email': 'rajesh.sharma@gmail.com',
        'address': '42, MG Road, Andheri West', 'city': 'Mumbai', 'state': 'Maharashtra', 'pincode': '400058',
        'pan': 'ABCPS1234K', 'aadhaar': '234567890123', 'uan': '100123456789',
        'doj': date(2021, 3, 1), 'department': 'Engineering', 'designation': 'Senior Software Engineer',
        'work_location': 'Mumbai', 'is_metro': True, 'blood_group': 'B+',
        'ctc': 1800000, 'variable_pct': 10,
        'bank': {'bank_name': 'HDFC Bank', 'account_number': '50100123456789', 'ifsc_code': 'HDFC0001234', 'branch': 'Andheri West'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Priya', 'last_name': 'Patel',
        'dob': date(1992, 8, 22), 'gender': 'Female',
        'mobile': '9876543211', 'personal_email': 'priya.patel@gmail.com',
        'address': '15, Koramangala 4th Block', 'city': 'Bengaluru', 'state': 'Karnataka', 'pincode': '560034',
        'pan': 'BHRPP5678L', 'aadhaar': '345678901234', 'uan': '100234567890',
        'doj': date(2022, 6, 15), 'department': 'Human Resources', 'designation': 'HR Manager',
        'work_location': 'Bengaluru', 'is_metro': True, 'blood_group': 'A+',
        'ctc': 1500000, 'variable_pct': 15,
        'bank': {'bank_name': 'ICICI Bank', 'account_number': '12340567890123', 'ifsc_code': 'ICIC0001234', 'branch': 'Koramangala'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Amit', 'last_name': 'Kumar',
        'dob': date(1988, 12, 3), 'gender': 'Male',
        'mobile': '9876543212', 'personal_email': 'amit.kumar@gmail.com',
        'address': '78, Sector 62', 'city': 'Noida', 'state': 'Uttar Pradesh', 'pincode': '201309',
        'pan': 'CDEPA9012M', 'aadhaar': '456789012345', 'uan': '100345678901',
        'doj': date(2020, 1, 10), 'department': 'Engineering', 'designation': 'Tech Lead',
        'work_location': 'Noida', 'is_metro': True, 'blood_group': 'O+',
        'ctc': 2400000, 'variable_pct': 10,
        'bank': {'bank_name': 'SBI', 'account_number': '32145678901234', 'ifsc_code': 'SBIN0001234', 'branch': 'Sector 62'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Sneha', 'last_name': 'Reddy',
        'dob': date(1994, 3, 18), 'gender': 'Female',
        'mobile': '9876543213', 'personal_email': 'sneha.reddy@gmail.com',
        'address': '23, Jubilee Hills', 'city': 'Hyderabad', 'state': 'Telangana', 'pincode': '500033',
        'pan': 'DEFRS3456N', 'aadhaar': '567890123456', 'uan': '100456789012',
        'doj': date(2023, 2, 1), 'department': 'Design', 'designation': 'UI/UX Designer',
        'work_location': 'Hyderabad', 'is_metro': True, 'blood_group': 'AB+',
        'ctc': 1200000, 'variable_pct': 5,
        'bank': {'bank_name': 'Axis Bank', 'account_number': '91700234567890', 'ifsc_code': 'UTIB0001234', 'branch': 'Jubilee Hills'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Vikram', 'last_name': 'Singh',
        'dob': date(1985, 7, 29), 'gender': 'Male',
        'mobile': '9876543214', 'personal_email': 'vikram.singh@gmail.com',
        'address': '56, Connaught Place', 'city': 'New Delhi', 'state': 'Delhi', 'pincode': '110001',
        'pan': 'EFGVS7890P', 'aadhaar': '678901234567', 'uan': '100567890123',
        'doj': date(2019, 8, 20), 'department': 'Sales', 'designation': 'Sales Director',
        'work_location': 'Delhi', 'is_metro': True, 'blood_group': 'B-',
        'ctc': 3000000, 'variable_pct': 20,
        'bank': {'bank_name': 'Kotak Mahindra Bank', 'account_number': '41230567891234', 'ifsc_code': 'KKBK0001234', 'branch': 'CP'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Ananya', 'last_name': 'Gupta',
        'dob': date(1996, 11, 8), 'gender': 'Female',
        'mobile': '9876543215', 'personal_email': 'ananya.gupta@gmail.com',
        'address': '102, Salt Lake, Sector V', 'city': 'Kolkata', 'state': 'West Bengal', 'pincode': '700091',
        'pan': 'FGHAG1234Q', 'aadhaar': '789012345678', 'uan': '100678901234',
        'doj': date(2023, 7, 3), 'department': 'Marketing', 'designation': 'Marketing Executive',
        'work_location': 'Kolkata', 'is_metro': True, 'blood_group': 'A-',
        'ctc': 800000, 'variable_pct': 10,
        'bank': {'bank_name': 'PNB', 'account_number': '01230456789012', 'ifsc_code': 'PUNB0001234', 'branch': 'Salt Lake'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Karthik', 'last_name': 'Nair',
        'dob': date(1991, 4, 25), 'gender': 'Male',
        'mobile': '9876543216', 'personal_email': 'karthik.nair@gmail.com',
        'address': '9, Infopark SEZ', 'city': 'Kochi', 'state': 'Kerala', 'pincode': '682042',
        'pan': 'GHIKN5678R', 'aadhaar': '890123456789', 'uan': '100789012345',
        'doj': date(2021, 11, 15), 'department': 'Finance', 'designation': 'Financial Analyst',
        'work_location': 'Kochi', 'is_metro': False, 'blood_group': 'O-',
        'ctc': 1100000, 'variable_pct': 5,
        'bank': {'bank_name': 'Federal Bank', 'account_number': '14560789012345', 'ifsc_code': 'FDRL0001234', 'branch': 'Infopark'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Deepika', 'last_name': 'Joshi',
        'dob': date(1993, 9, 12), 'gender': 'Female',
        'mobile': '9876543217', 'personal_email': 'deepika.joshi@gmail.com',
        'address': '33, Baner Road', 'city': 'Pune', 'state': 'Maharashtra', 'pincode': '411045',
        'pan': 'HIJDJ9012S', 'aadhaar': '901234567890', 'uan': '100890123456',
        'doj': date(2022, 4, 18), 'department': 'Engineering', 'designation': 'Software Engineer',
        'work_location': 'Pune', 'is_metro': True, 'blood_group': 'B+',
        'ctc': 1000000, 'variable_pct': 0,
        'bank': {'bank_name': 'HDFC Bank', 'account_number': '50100987654321', 'ifsc_code': 'HDFC0005678', 'branch': 'Baner'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Mohammed', 'last_name': 'Irfan',
        'dob': date(1989, 1, 30), 'gender': 'Male',
        'mobile': '9876543218', 'personal_email': 'mohammed.irfan@gmail.com',
        'address': '67, Anna Nagar', 'city': 'Chennai', 'state': 'Tamil Nadu', 'pincode': '600040',
        'pan': 'IJKMI3456T', 'aadhaar': '012345678901', 'uan': '100901234567',
        'doj': date(2020, 9, 7), 'department': 'Operations', 'designation': 'Operations Manager',
        'work_location': 'Chennai', 'is_metro': True, 'blood_group': 'A+',
        'ctc': 1600000, 'variable_pct': 10,
        'bank': {'bank_name': 'Indian Bank', 'account_number': '67890123456789', 'ifsc_code': 'IDIB0001234', 'branch': 'Anna Nagar'},
        'password': 'Employee@123'
    },
    {
        'first_name': 'Ritu', 'last_name': 'Verma',
        'dob': date(1995, 6, 5), 'gender': 'Female',
        'mobile': '9876543219', 'personal_email': 'ritu.verma@gmail.com',
        'address': '45, Civil Lines', 'city': 'Lucknow', 'state': 'Uttar Pradesh', 'pincode': '226001',
        'pan': 'JKLRV7890U', 'aadhaar': '123456789012', 'uan': '101012345678',
        'doj': date(2024, 1, 8), 'department': 'Legal', 'designation': 'Legal Counsel',
        'work_location': 'Lucknow', 'is_metro': False, 'blood_group': 'O+',
        'ctc': 1400000, 'variable_pct': 5,
        'bank': {'bank_name': 'Bank of Baroda', 'account_number': '78901234567890', 'ifsc_code': 'BARB0001234', 'branch': 'Civil Lines'},
        'password': 'Employee@123'
    }
]


def seed():
    with app.app_context():
        # Check if employees already exist
        if Employee.query.count() > 0:
            print("[!] Employees already exist. Skipping seed.")
            print("    To re-seed, delete hrms.db and run again.")
            return

        print("[*] Seeding 10 sample employees...")

        for i, emp_data in enumerate(SAMPLE_EMPLOYEES):
            # Find department
            dept = Department.query.filter_by(name=emp_data['department']).first()
            dept_id = dept.id if dept else None

            # Create employee
            emp = Employee(
                emp_code=f"EMP{i+1:04d}",
                first_name=emp_data['first_name'],
                last_name=emp_data['last_name'],
                dob=emp_data['dob'],
                gender=emp_data['gender'],
                mobile=emp_data['mobile'],
                personal_email=emp_data['personal_email'],
                address=emp_data['address'],
                city=emp_data['city'],
                state=emp_data['state'],
                pincode=emp_data['pincode'],
                pan=emp_data['pan'],
                aadhaar=emp_data['aadhaar'],
                uan=emp_data['uan'],
                doj=emp_data['doj'],
                department_id=dept_id,
                designation=emp_data['designation'],
                employment_type='Full-Time',
                work_location=emp_data['work_location'],
                is_metro=emp_data['is_metro'],
                blood_group=emp_data.get('blood_group'),
                nationality='Indian'
            )
            db.session.add(emp)
            db.session.flush()

            # Bank details
            bank = emp_data['bank']
            bd = BankDetail(
                employee_id=emp.id,
                bank_name=bank['bank_name'],
                account_number=bank['account_number'],
                ifsc_code=bank['ifsc_code'],
                branch=bank['branch'],
                account_type='Savings'
            )
            db.session.add(bd)

            # Create user account
            user = User(
                email=emp_data['personal_email'].lower(),
                role='employee',
                employee_id=emp.id
            )
            user.set_password(emp_data['password'])
            db.session.add(user)

            # Calculate and assign salary
            ctc = emp_data['ctc']
            var_pct = emp_data['variable_pct']
            calc = calculate_ctc(ctc, var_pct, emp_data['is_metro'], 'Maharashtra')

            ss = SalaryStructure(
                employee_id=emp.id,
                ctc_annual=calc['ctc_annual'],
                variable_pct=calc['variable_pct'],
                basic=calc['basic'],
                hra=calc['hra'],
                special_allowance=calc['special_allowance'],
                conveyance=calc['conveyance'],
                medical_allowance=calc['medical_allowance'],
                lta=calc['lta'],
                pf_employee=calc['pf_employee'],
                pf_employer=calc['pf_employer'],
                professional_tax=calc['professional_tax'],
                gratuity=calc['gratuity'],
                tds_monthly=calc['tds_monthly'],
                gross_monthly=calc['gross_monthly'],
                net_monthly=calc['net_monthly'],
                effective_from=emp_data['doj']
            )
            db.session.add(ss)

            print(f"  [+] {emp.full_name} ({emp.emp_code}) - CTC: {ctc:,.0f} - Net: {calc['net_monthly']:,.0f}/mo")

        db.session.commit()
        print("[OK] All 10 employees created with salary structures.")

        # Generate payslips for last 3 months
        print("\n[*] Generating sample payslips (Jan-Mar 2026)...")
        employees = Employee.query.all()
        gen_folder = os.path.join(app.config['GENERATED_FOLDER'], 'payslips')
        os.makedirs(gen_folder, exist_ok=True)

        for month in [1, 2, 3]:
            year = 2026
            for emp in employees:
                ss = emp.salary_structure
                if not ss:
                    continue

                working_days = 26
                p = Payslip(
                    employee_id=emp.id,
                    month=month,
                    year=year,
                    working_days=working_days,
                    present_days=working_days,
                    basic=ss.basic,
                    hra=ss.hra,
                    special_allowance=ss.special_allowance,
                    conveyance=ss.conveyance,
                    medical_allowance=ss.medical_allowance,
                    lta=ss.lta,
                    gross_earnings=ss.gross_monthly,
                    pf_employee=ss.pf_employee,
                    professional_tax=ss.professional_tax,
                    tds=ss.tds_monthly,
                    total_deductions=ss.pf_employee + ss.professional_tax + ss.tds_monthly,
                    net_salary=ss.net_monthly
                )
                db.session.add(p)
                db.session.flush()

                # Generate PDF
                pdf_path = os.path.join(gen_folder, f"payslip_{emp.emp_code}_{year}_{month:02d}.pdf")
                try:
                    generate_payslip_pdf(
                        p, emp,
                        app.config['COMPANY_NAME'],
                        app.config['COMPANY_ADDRESS'],
                        pdf_path
                    )
                    p.pdf_path = pdf_path
                except Exception as e:
                    print(f"  [!] PDF error for {emp.emp_code}: {e}")

            print(f"  [+] Month {month}/2026 - {len(employees)} payslips generated")

        db.session.commit()
        print("[OK] 30 payslips generated (3 months x 10 employees).")

        # Summary
        print("\n" + "=" * 60)
        print("  SEED COMPLETE")
        print("=" * 60)
        print(f"  Employees:  {Employee.query.count()}")
        print(f"  Departments: {Department.query.count()}")
        print(f"  Payslips:   {Payslip.query.count()}")
        print(f"  Users:      {User.query.count()}")
        print()
        print("  Logins:")
        print("  Admin:    admin@hrms.com / Admin@123")
        print("  Employee: rajesh.sharma@gmail.com / Employee@123")
        print("            priya.patel@gmail.com / Employee@123")
        print("            (... all employees use Employee@123)")
        print("=" * 60)


if __name__ == '__main__':
    seed()
