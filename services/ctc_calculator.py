"""
Indian CTC Calculator — FY 2024-25
Computes full salary structure from annual CTC + variable %.
"""


PF_WAGE_CEILING = 15000  # Max basic for PF calculation
PF_RATE = 0.12           # 12% of basic (both employee and employer)
GRATUITY_RATE = 4.81 / 100  # 4.81% of basic
PROFESSIONAL_TAX_MONTHLY = 200  # Fixed ₹200/month for all employees
HEALTH_INSURANCE_MONTHLY = 0  # Health insurance not deducted from payslip


def calculate_ctc(ctc_annual, variable_pct=0.0, is_metro=True, state='Maharashtra'):
    """
    Returns full salary breakdown dict.
    ctc_annual: Total annual CTC in INR
    variable_pct: Variable pay as % of CTC (0-100)
    is_metro: True for metro HRA (50%), False for non-metro (40%)
    state: For reference only (PT is fixed at ₹200)
    """
    fixed_ctc = ctc_annual * (1 - variable_pct / 100)
    variable_annual = ctc_annual * (variable_pct / 100)

    # Basic = 40% of fixed CTC
    basic_annual = round(fixed_ctc * 0.40)
    basic_monthly = round(basic_annual / 12)

    # HRA = 50% of basic (metro) / 40% non-metro
    hra_rate = 0.50 if is_metro else 0.40
    hra_monthly = round(basic_monthly * hra_rate)

    # PF (capped at PF_WAGE_CEILING)
    pf_basic = min(basic_monthly, PF_WAGE_CEILING)
    pf_employee_monthly = round(pf_basic * PF_RATE)
    pf_employer_monthly = round(pf_basic * PF_RATE)

    # Gratuity (employer cost)
    gratuity_monthly = round(basic_monthly * GRATUITY_RATE)

    # Conveyance (standard)
    conveyance_monthly = 1600

    # Medical Allowance
    medical_monthly = 1250

    # LTA (5% of basic)
    lta_monthly = round(basic_monthly * 0.05)

    # Total known components
    known = (basic_monthly + hra_monthly + pf_employee_monthly +
             pf_employer_monthly + gratuity_monthly +
             conveyance_monthly + medical_monthly + lta_monthly)

    # Fixed CTC monthly
    fixed_monthly = round(fixed_ctc / 12)

    # Special Allowance = remainder of fixed monthly CTC
    special_allowance_monthly = max(0, fixed_monthly - known)

    # Gross earnings (employee gets)
    gross_monthly = (basic_monthly + hra_monthly + special_allowance_monthly +
                     conveyance_monthly + medical_monthly + lta_monthly)

    # Professional Tax — Fixed ₹200/month
    pt_monthly = PROFESSIONAL_TAX_MONTHLY

    # Health Insurance — Fixed monthly deduction
    health_insurance_monthly = HEALTH_INSURANCE_MONTHLY

    # TDS estimation (monthly)
    tds_monthly = estimate_tds_monthly(basic_annual, hra_monthly * 12,
                                       special_allowance_monthly * 12,
                                       conveyance_monthly * 12,
                                       medical_monthly * 12,
                                       lta_monthly * 12,
                                       pf_employee_monthly * 12)

    # Net salary
    total_deductions_monthly = pf_employee_monthly + pt_monthly + health_insurance_monthly + tds_monthly
    net_monthly = gross_monthly - total_deductions_monthly

    return {
        'ctc_annual': ctc_annual,
        'fixed_ctc_annual': round(fixed_ctc),
        'variable_annual': round(variable_annual),
        'variable_pct': variable_pct,

        # Monthly earnings
        'basic': basic_monthly,
        'hra': hra_monthly,
        'special_allowance': special_allowance_monthly,
        'conveyance': conveyance_monthly,
        'medical_allowance': medical_monthly,
        'lta': lta_monthly,
        'gross_monthly': gross_monthly,

        # Monthly deductions
        'pf_employee': pf_employee_monthly,
        'pf_employer': pf_employer_monthly,
        'professional_tax': pt_monthly,
        'health_insurance': health_insurance_monthly,
        'gratuity': gratuity_monthly,
        'tds_monthly': round(tds_monthly),
        'total_deductions': round(total_deductions_monthly),
        'net_monthly': round(net_monthly),

        # Annual
        'basic_annual': basic_annual,
        'hra_annual': hra_monthly * 12,
        'gross_annual': gross_monthly * 12,
        'pf_annual': pf_employee_monthly * 12,
        'tds_annual': round(tds_monthly * 12),
        'net_annual': round(net_monthly * 12),

        # Meta
        'is_metro': is_metro,
        'state': state
    }


def estimate_tds_monthly(basic_annual, hra_annual, special_annual,
                          conveyance_annual, medical_annual,
                          lta_annual, pf_annual):
    """
    Estimate TDS under New Tax Regime (FY 2024-25).
    Standard deduction: 75,000
    No HRA/80C exemptions under new regime.
    """
    gross_annual = (basic_annual + hra_annual + special_annual +
                    conveyance_annual + medical_annual + lta_annual)

    standard_deduction = 75000
    taxable_income = max(0, gross_annual - standard_deduction)

    tax = calculate_new_regime_tax(taxable_income)

    # Rebate u/s 87A — if taxable income <= 7L, tax = 0
    if taxable_income <= 700000:
        tax = 0

    # Health & Education Cess 4%
    cess = tax * 0.04
    total_tax = tax + cess

    return round(total_tax / 12, 2)


def calculate_new_regime_tax(taxable_income):
    """New tax regime slabs FY 2024-25"""
    slabs = [
        (300000, 0.00),
        (600000, 0.05),
        (900000, 0.10),
        (1200000, 0.15),
        (1500000, 0.20),
        (float('inf'), 0.30)
    ]
    tax = 0
    prev_limit = 0
    for limit, rate in slabs:
        if taxable_income <= prev_limit:
            break
        taxable_in_slab = min(taxable_income, limit) - prev_limit
        tax += taxable_in_slab * rate
        prev_limit = limit
    return tax


def calculate_old_regime_tax(taxable_income):
    """Old tax regime slabs"""
    slabs = [
        (250000, 0.00),
        (500000, 0.05),
        (1000000, 0.20),
        (float('inf'), 0.30)
    ]
    tax = 0
    prev_limit = 0
    for limit, rate in slabs:
        if taxable_income <= prev_limit:
            break
        taxable_in_slab = min(taxable_income, limit) - prev_limit
        tax += taxable_in_slab * rate
        prev_limit = limit
    return tax
