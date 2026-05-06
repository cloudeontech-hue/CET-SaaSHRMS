"""
Letter template engine — renders templates with employee data substitution.
"""
import calendar as _cal
from datetime import datetime, date, timedelta

MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June',
               'July', 'August', 'September', 'October', 'November', 'December']


# ── Holiday helpers ────────────────────────────────────────────────────────────

def _nth_weekday(n, weekday, month, year):
    """Return the nth occurrence (1-based) of weekday (0=Mon) in month/year."""
    count = 0
    for day in range(1, _cal.monthrange(year, month)[1] + 1):
        if date(year, month, day).weekday() == weekday:
            count += 1
            if count == n:
                return date(year, month, day)
    return None


def _last_weekday(weekday, month, year):
    """Return the last occurrence of weekday in month/year."""
    result = None
    for day in range(1, _cal.monthrange(year, month)[1] + 1):
        if date(year, month, day).weekday() == weekday:
            result = date(year, month, day)
    return result


def _us_federal_holidays(year):
    """US federal public holidays for a given year."""
    h = {
        date(year, 1, 1),                        # New Year's Day
        _nth_weekday(3, 0, 1, year),             # MLK Day — 3rd Monday Jan
        _nth_weekday(3, 0, 2, year),             # Presidents Day — 3rd Monday Feb
        _last_weekday(0, 5, year),               # Memorial Day — Last Monday May
        date(year, 6, 19),                       # Juneteenth
        date(year, 7, 4),                        # Independence Day
        _nth_weekday(1, 0, 9, year),             # Labor Day — 1st Monday Sep
        _nth_weekday(2, 0, 10, year),            # Columbus Day — 2nd Monday Oct
        date(year, 11, 11),                      # Veterans Day
        _nth_weekday(4, 3, 11, year),            # Thanksgiving — 4th Thursday Nov
        date(year, 12, 25),                      # Christmas
    }
    return {d for d in h if d is not None}


def _indian_fixed_holidays(year):
    """Indian fixed national / gazetted public holidays."""
    return {
        date(year, 1, 1),    # New Year's Day
        date(year, 1, 26),   # Republic Day
        date(year, 4, 14),   # Dr. Ambedkar Jayanti
        date(year, 8, 15),   # Independence Day
        date(year, 10, 2),   # Gandhi Jayanti
        date(year, 12, 25),  # Christmas Day
    }


# Indian variable/lunar holidays 2024-2029 (approx official dates)
_INDIAN_VARIABLE = {
    # Maha Shivratri
    date(2024,3,8), date(2025,2,26), date(2026,2,15), date(2027,3,7), date(2028,2,24), date(2029,3,15),
    # Holi
    date(2024,3,25), date(2025,3,14), date(2026,3,3), date(2027,3,22), date(2028,3,11), date(2029,3,1),
    # Good Friday
    date(2024,3,29), date(2025,4,18), date(2026,4,3), date(2027,3,26), date(2028,4,14), date(2029,3,30),
    # Ram Navami
    date(2024,4,17), date(2025,4,6), date(2026,3,26), date(2027,4,15), date(2028,4,3), date(2029,4,22),
    # Eid ul-Fitr
    date(2024,4,10), date(2025,3,31), date(2026,3,20), date(2027,3,9), date(2028,2,27), date(2029,2,16),
    # Buddha Purnima
    date(2024,5,23), date(2025,5,12), date(2026,5,31), date(2027,5,20), date(2028,5,9), date(2029,5,27),
    # Eid ul-Adha
    date(2024,6,17), date(2025,6,7), date(2026,5,27), date(2027,5,17), date(2028,5,5), date(2029,4,24),
    # Muharram
    date(2024,7,17), date(2025,7,6), date(2026,6,25), date(2027,6,15), date(2028,6,3), date(2029,5,23),
    # Janmashtami
    date(2024,8,26), date(2025,8,16), date(2026,8,5), date(2027,8,25), date(2028,8,13), date(2029,9,1),
    # Milad-un-Nabi
    date(2024,9,16), date(2025,9,5), date(2026,8,25), date(2027,8,14), date(2028,8,3), date(2029,7,23),
    # Dussehra (Vijayadashami)
    date(2024,10,12), date(2025,10,2), date(2026,10,20), date(2027,10,10), date(2028,9,28), date(2029,10,17),
    # Diwali (Lakshmi Puja)
    date(2024,11,1), date(2025,10,20), date(2026,11,8), date(2027,10,29), date(2028,10,17), date(2029,11,5),
    # Diwali next day (Govardhan Puja)
    date(2024,11,2), date(2025,10,21), date(2026,11,9), date(2027,10,30), date(2028,10,18), date(2029,11,6),
    # Guru Nanak Jayanti
    date(2024,11,15), date(2025,11,5), date(2026,11,24), date(2027,11,13), date(2028,11,2), date(2029,11,21),
    # Christmas Eve
    date(2024,12,24), date(2025,12,24), date(2026,12,24), date(2027,12,24), date(2028,12,24), date(2029,12,24),
}


def _all_holidays(year):
    """Combined Indian + US holidays for the given year."""
    var = {d for d in _INDIAN_VARIABLE if d.year == year}
    return _indian_fixed_holidays(year) | _us_federal_holidays(year) | var


def _subtract_one_month(d):
    """Return date exactly 1 calendar month before d (clamped to month end)."""
    month = d.month - 1 or 12
    year  = d.year - (1 if d.month == 1 else 0)
    day   = min(d.day, _cal.monthrange(year, month)[1])
    return date(year, month, day)


def get_offer_letter_date(doj):
    """
    Compute the offer letter issue date:
      • Start from exactly 1 calendar month before doj
      • If that date is a Saturday, Sunday, or Indian/US public holiday,
        step backward day by day until a valid working day is found.
    Returns a date object.
    """
    issued = _subtract_one_month(doj)
    # Build holiday set covering both months (in case we cross a year boundary)
    holidays = _all_holidays(issued.year) | _all_holidays(doj.year)
    # Step backward until Mon–Fri non-holiday
    while issued.weekday() >= 5 or issued in holidays:
        issued -= timedelta(days=1)
    return issued

DEFAULT_TEMPLATES = {
    'offer_letter': {
        'title': 'Offer Letter',
        'content_html': """<div class="letter">
<p>Date: {{date}}</p>
<p>Ref: {{reference_number}}</p>
<br>
<p>Dear {{employee_name}},</p>
<br>
<p>We are pleased to offer you the position of <strong>{{designation}}</strong> in our <strong>{{department}}</strong> department at <strong>{{company_name}}</strong>.</p>
<br>
<p><strong>Terms of Employment:</strong></p>
<ul>
  <li>Date of Joining: {{doj}}</li>
  <li>Annual CTC: Rs.{{ctc_annual}}</li>
  <li>Employment Type: {{employment_type}}</li>
  <li>Work Location: {{work_location}}</li>
</ul>
<br>
<p>This offer is subject to satisfactory completion of background verification and submission of required documents.</p>
<br>
<p>Please sign and return a copy of this letter as your acceptance.</p>
<br>
<p>We look forward to having you on our team!</p>
</div>"""
    },
    'experience_letter': {
        'title': 'Experience Letter',
        'content_html': """<div class="letter">
<p>Date: {{date}}</p>
<p>Ref: {{reference_number}}</p>
<br>
<p>To Whom It May Concern,</p>
<br>
<p>This is to certify that <strong>{{employee_name}}</strong> (Employee ID: {{emp_code}}) was employed with <strong>{{company_name}}</strong> as <strong>{{designation}}</strong> in the <strong>{{department}}</strong> department from <strong>{{doj}}</strong> to <strong>{{doe}}</strong>.</p>
<br>
<p>During their tenure, {{employee_name}} demonstrated excellent skills, dedication and professionalism. We wish them the very best in their future endeavours.</p>
<br>
<p>Yours sincerely,</p>
<br>
<p><strong>{{signatory_name}}</strong><br>{{signatory_designation}}<br>{{company_name}}</p>
</div>"""
    },
    'relieving_letter': {
        'title': 'Relieving Letter',
        'content_html': """<div class="letter">
<p>Date: {{date}}</p>
<p>Ref: {{reference_number}}</p>
<br>
<p>Dear {{employee_name}},</p>
<br>
<p>This is to confirm that you have been relieved from your duties as <strong>{{designation}}</strong> in the <strong>{{department}}</strong> department at <strong>{{company_name}}</strong>, effective <strong>{{doe}}</strong>.</p>
<br>
<p>You joined our organisation on <strong>{{doj}}</strong> and served for a period of {{tenure}}. We appreciate your contributions and wish you success in your future career.</p>
<br>
<p>All company property has been returned and your full and final settlement will be processed as per company policy.</p>
<br>
<p>Yours sincerely,</p>
<br>
<p><strong>{{signatory_name}}</strong><br>{{signatory_designation}}<br>{{company_name}}</p>
</div>"""
    },
    'residence_proof': {
        'title': 'Residence Proof Letter',
        'content_html': """<div class="letter">
<p>Date: {{date}}</p>
<p>Ref: {{reference_number}}</p>
<br>
<p>To Whom It May Concern,</p>
<br>
<p>This is to certify that <strong>{{employee_name}}</strong> (Employee ID: {{emp_code}}), currently employed as <strong>{{designation}}</strong> at <strong>{{company_name}}</strong>, resides at:</p>
<br>
<p><strong>{{address}}</strong></p>
<br>
<p>This letter is issued at the request of the employee for official purposes.</p>
<br>
<p>Yours sincerely,</p>
<br>
<p><strong>{{signatory_name}}</strong><br>{{signatory_designation}}<br>{{company_name}}</p>
</div>"""
    },
    'salary_certificate': {
        'title': 'Salary Certificate',
        'content_html': """<div class="letter">
<p>Date: {{date}}</p>
<p>Ref: {{reference_number}}</p>
<br>
<p>To Whom It May Concern,</p>
<br>
<p>This is to certify that <strong>{{employee_name}}</strong> (Employee ID: {{emp_code}}) is currently employed as <strong>{{designation}}</strong> in the <strong>{{department}}</strong> department at <strong>{{company_name}}</strong> since <strong>{{doj}}</strong>.</p>
<br>
<p><strong>Salary Details:</strong></p>
<table border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse;width:100%">
  <tr><td>Gross Monthly Salary</td><td>Rs.{{gross_monthly}}</td></tr>
  <tr><td>Net Monthly Salary</td><td>Rs.{{net_monthly}}</td></tr>
  <tr><td>Annual CTC</td><td>Rs.{{ctc_annual}}</td></tr>
</table>
<br>
<p>This letter is issued at the request of the employee for official purposes.</p>
<br>
<p>Yours sincerely,</p>
<br>
<p><strong>{{signatory_name}}</strong><br>{{signatory_designation}}<br>{{company_name}}</p>
</div>"""
    },
    'hike_letter': {
        'title': 'Salary Revision / Hike Letter',
        'content_html': """<div class="letter">
<p>Date: {{date}}</p>
<p>Ref: {{reference_number}}</p>
<br>
<p>Dear <strong>{{employee_name}}</strong>,</p>
<br>
<p><strong>Subject: Salary Revision - Effective {{effective_date}}</strong></p>
<br>
<p>We are pleased to inform you that based on your performance review and contribution to <strong>{{company_name}}</strong>, the management has decided to revise your compensation.</p>
<br>
<p><strong>Revised Compensation Details:</strong></p>
<table border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse;width:100%">
  <tr><td><strong>Particulars</strong></td><td><strong>Previous (Monthly)</strong></td><td><strong>Revised (Monthly)</strong></td></tr>
  <tr><td>Annual CTC</td><td>Rs.{{prev_ctc}}</td><td>Rs.{{new_ctc}}</td></tr>
  <tr><td>Basic Pay</td><td>Rs.{{prev_basic}}</td><td>Rs.{{new_basic}}</td></tr>
  <tr><td>HRA</td><td>Rs.{{prev_hra}}</td><td>Rs.{{new_hra}}</td></tr>
  <tr><td>Special Allowance</td><td>Rs.{{prev_special}}</td><td>Rs.{{new_special}}</td></tr>
  <tr><td>Gross Monthly</td><td>Rs.{{prev_gross}}</td><td>Rs.{{new_gross}}</td></tr>
  <tr><td>Net Monthly</td><td>Rs.{{prev_net}}</td><td>Rs.{{new_net}}</td></tr>
</table>
<br>
<p><strong>Hike Percentage: {{hike_pct}}%</strong></p>
<br>
<p>Your designation remains <strong>{{designation}}</strong> in the <strong>{{department}}</strong> department. All other terms and conditions of your employment remain unchanged.</p>
<br>
<p>We appreciate your hard work and dedication, and look forward to your continued contributions.</p>
<br>
<p>Congratulations!</p>
<br>
<p>Yours sincerely,</p>
<br>
<p><strong>{{signatory_name}}</strong><br>{{signatory_designation}}<br>{{company_name}}</p>
</div>"""
    }
}


def get_employee_context(employee, company_name, company_address, **extra):
    """Build template context dict from employee object."""
    ss = employee.salary_structure

    def calc_tenure(doj, doe):
        if not doj:
            return 'N/A'
        end = doe or datetime.today().date()
        delta = end - doj
        months = delta.days // 30
        years = months // 12
        rem_months = months % 12
        parts = []
        if years:
            parts.append(f"{years} year{'s' if years > 1 else ''}")
        if rem_months:
            parts.append(f"{rem_months} month{'s' if rem_months > 1 else ''}")
        return ', '.join(parts) or 'Less than a month'

    ctx = {
        'employee_name': employee.full_name,
        'emp_code': employee.emp_code,
        'designation': employee.designation or 'N/A',
        'department': employee.department.name if employee.department else 'N/A',
        'doj': employee.doj.strftime('%d %B %Y') if employee.doj else 'N/A',
        'doe': employee.doe.strftime('%d %B %Y') if employee.doe else 'N/A',
        'address': employee.address or 'N/A',
        'employment_type': employee.employment_type or 'Full-Time',
        'work_location': employee.work_location or company_address,
        'ctc_annual': f"{ss.ctc_annual:,.0f}" if ss else 'N/A',
        'gross_monthly': f"{ss.gross_monthly:,.0f}" if ss else 'N/A',
        'net_monthly': f"{ss.net_monthly:,.0f}" if ss else 'N/A',
        'tenure': calc_tenure(employee.doj, employee.doe),
        'company_name': company_name,
        'company_address': company_address,
        'date': datetime.today().strftime('%d %B %Y'),
        'effective_date': datetime.today().strftime('%d %B %Y'),
        'signatory_name': extra.get('signatory_name', 'HR Department'),
        'signatory_designation': extra.get('signatory_designation', 'Human Resources'),
    }
    # Merge any extra context (for hike letter etc.)
    ctx.update(extra)
    return ctx


def render_template_content(template_html, context):
    """Simple {{key}} substitution."""
    result = template_html
    for key, value in context.items():
        result = result.replace('{{' + key + '}}', str(value))
    return result
