"""
Form-16 and full-year tax computation.
"""
from services.ctc_calculator import (calculate_new_regime_tax,
                                      calculate_old_regime_tax)

MONTHS = ['April', 'May', 'June', 'July', 'August', 'September',
          'October', 'November', 'December', 'January', 'February', 'March']


def get_financial_year_label(year):
    """year = calendar year of April. E.g. 2024 → FY 2024-25"""
    return f"FY {year}-{str(year + 1)[-2:]}"


def compute_annual_tax_summary(salary_structure, payslips_list):
    """
    Compute full year tax summary for Form-16.
    payslips_list: list of Payslip objects for the financial year.
    """
    total_gross = sum(p.gross_earnings for p in payslips_list)
    total_pf = sum(p.pf_employee for p in payslips_list)
    total_pt = sum(p.professional_tax for p in payslips_list)
    total_tds = sum(p.tds for p in payslips_list)
    total_net = sum(p.net_salary for p in payslips_list)

    standard_deduction = 75000
    taxable_income = max(0, total_gross - standard_deduction)

    # New regime
    new_tax = calculate_new_regime_tax(taxable_income)
    new_rebate = new_tax if taxable_income <= 700000 else 0
    new_cess = (new_tax - new_rebate) * 0.04
    new_total = (new_tax - new_rebate) + new_cess

    # Old regime
    old_80c = min(total_pf, 150000)
    old_taxable = max(0, taxable_income - old_80c - 50000)  # 50k standard
    old_tax = calculate_old_regime_tax(old_taxable)
    old_rebate = old_tax if old_taxable <= 500000 else 0
    old_cess = (old_tax - old_rebate) * 0.04
    old_total = (old_tax - old_rebate) + old_cess

    return {
        'total_gross': round(total_gross),
        'standard_deduction': standard_deduction,
        'taxable_income': round(taxable_income),
        'total_pf': round(total_pf),
        'total_pt': round(total_pt),
        'total_tds_deducted': round(total_tds),
        'total_net': round(total_net),

        'new_regime': {
            'gross': round(total_gross),
            'standard_deduction': standard_deduction,
            'taxable_income': round(taxable_income),
            'tax_before_cess': round(new_tax - new_rebate),
            'rebate_87a': round(new_rebate),
            'cess': round(new_cess),
            'total_tax': round(new_total),
            'balance_tds': round(new_total - total_tds)
        },
        'old_regime': {
            'gross': round(total_gross),
            'standard_deduction': 50000,
            'deduction_80c': round(old_80c),
            'taxable_income': round(old_taxable),
            'tax_before_cess': round(old_tax - old_rebate),
            'rebate_87a': round(old_rebate),
            'cess': round(old_cess),
            'total_tax': round(old_total),
            'balance_tds': round(old_total - total_tds)
        }
    }
