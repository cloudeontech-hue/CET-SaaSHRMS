"""
PDF generation using ReportLab.
Generates: Payslips (3 templates), Letters, Form-16.
"""
import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib import colors
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                 Table, TableStyle, HRFlowable, Image,
                                 KeepTogether)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

MONTH_NAMES = ['', 'January', 'February', 'March', 'April', 'May', 'June',
               'July', 'August', 'September', 'October', 'November', 'December']

MONTH_SHORT = ['', 'JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN',
               'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']

FONT = 'Courier'
FONT_BOLD = 'Courier-Bold'
BORDER_COLOR = colors.black

BRAND_COLOR = colors.HexColor('#1a237e')
ACCENT_COLOR = colors.HexColor('#3949ab')
LIGHT_BG = colors.HexColor('#e8eaf6')
TEXT_COLOR = colors.HexColor('#212121')
MUTED_COLOR = colors.HexColor('#757575')
GREEN_BG = colors.HexColor('#e8f5e9')
GREEN_DARK = colors.HexColor('#2e7d32')
GREEN_ACCENT = colors.HexColor('#4caf50')
DOTTED_COLOR = colors.HexColor('#cccccc')


def fmt(n):
    if n is None:
        n = 0
    return f"{n:.2f}"


def _net_in_words(amount):
    """Convert amount to Indian Rupee words."""
    try:
        from num2words import num2words
        words = num2words(int(amount), lang='en_IN', to='cardinal').title()
        return f"Indian Rupee {words} Only"
    except Exception:
        return ""


def _safe_image(path, max_width=None, max_height=None):
    """Return an Image flowable from a local path or a URL (Supabase Storage)."""
    if not path:
        return None
    try:
        import io as _io
        from reportlab.lib.utils import ImageReader

        if path.startswith('http'):
            # Fetch from Supabase Storage / any URL
            from services.storage import get_image_for_pdf
            data = get_image_for_pdf(path)
            if not data:
                return None
            src = _io.BytesIO(data)
        elif os.path.exists(path):
            src = path
        else:
            return None

        reader = ImageReader(src)
        iw, ih = reader.getSize()
        if iw == 0 or ih == 0:
            return None
        aspect = iw / ih
        w, h = iw, ih
        if max_width and w > max_width:
            w = max_width
            h = w / aspect
        if max_height and h > max_height:
            h = max_height
            w = h * aspect
        if max_width and w > max_width:
            w = max_width
            h = w / aspect
        # Re-create BytesIO for Image (ImageReader consumed previous one)
        if path.startswith('http'):
            from services.storage import get_image_for_pdf
            data2 = get_image_for_pdf(path)
            return Image(_io.BytesIO(data2), width=w, height=h)
        return Image(path, width=w, height=h)
    except Exception:
        return None


def _get_payslip_data(payslip, employee):
    """Extract common data dict from payslip + employee objects."""
    bank_name = '-'
    bank_account = '-'
    if employee.bank_details:
        bank_name = employee.bank_details.bank_name or '-'
        bank_account = employee.bank_details.account_number or '-'
    return {
        'emp_name': employee.full_name,
        'emp_code': employee.emp_code,
        'designation': employee.designation or '-',
        'department': employee.department.name if employee.department else '-',
        'doj': employee.doj.strftime('%d/%m/%Y') if employee.doj else '-',
        'pf_number': employee.pf_number or '-',
        'uan': employee.uan or '-',
        'bank_name': bank_name,
        'bank_account': bank_account,
        'pan': employee.pan or '-',
        'working_days': payslip.working_days,
        'lop_days': payslip.lop_days or 0,
        'paid_days': getattr(payslip, 'paid_days', None) or payslip.present_days or 0,
        'month': payslip.month,
        'year': payslip.year,
        'basic': payslip.basic,
        'hra': payslip.hra,
        'conveyance': payslip.conveyance,
        'medical': payslip.medical_allowance,
        'special': payslip.special_allowance or 0,
        'lta': payslip.lta or 0,
        'other_earnings': payslip.other_earnings or 0,
        'gross': payslip.gross_earnings,
        'pf': payslip.pf_employee,
        'health_insurance': getattr(payslip, 'health_insurance', 0) or 0,
        'pt': payslip.professional_tax,
        'tds': payslip.tds,
        'other_deductions': payslip.other_deductions or 0,
        'total_deductions': payslip.total_deductions,
        'net': payslip.net_salary,
    }


def _stamp_signature_block(cs, font='Courier', font_bold='Courier-Bold', for_letter=False):
    """Build stamp + signature flowable row. Returns list or None."""
    if not cs:
        return None
    # For letters, always show both stamp and signature regardless of payslip toggles
    show_sig   = True if for_letter else (cs.show_signature_on_payslip if cs.show_signature_on_payslip is not None else True)
    show_stamp = True if for_letter else (cs.show_stamp_on_payslip     if cs.show_stamp_on_payslip     is not None else True)
    stamp_img = _safe_image(cs.stamp_path, max_width=3.5*cm, max_height=3*cm) if show_stamp else None
    sig_img   = _safe_image(cs.signatory_signature_path, max_width=3.5*cm, max_height=2*cm) if show_sig else None
    sig_parts = []
    if sig_img:
        sig_parts.append(sig_img)
    # Show signatory name/designation only when a signature image is actually uploaded
    # (avoids floating "HR Department / Human Resources" text with no image)
    if not for_letter and sig_img and cs.signatory_name:
        sig_name = cs.signatory_name
        sig_desig = cs.signatory_designation or ''
        sig_parts.append(Paragraph(f"<b>{sig_name}</b>",
                         ParagraphStyle('sn', fontSize=9, fontName=font_bold, alignment=TA_CENTER)))
        if sig_desig:
            sig_parts.append(Paragraph(sig_desig,
                             ParagraphStyle('sd', fontSize=8, fontName=font, alignment=TA_CENTER,
                                            textColor=MUTED_COLOR)))
    footer_cells = [
        stamp_img if stamp_img else Paragraph('', ParagraphStyle('e', fontSize=1)),
        Paragraph('', ParagraphStyle('e2', fontSize=1)),
        sig_parts,
    ]
    t = Table([footer_cells], colWidths=[5*cm, 8.5*cm, 5*cm])
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (2, 0), (2, 0), 'CENTER'),
    ]))
    return t


# ═══════════════════════════════════════════════════════════════
#  PAYSLIP DISPATCHER — selects template by name
# ═══════════════════════════════════════════════════════════════

PAYSLIP_TEMPLATES = {}  # filled below


def generate_payslip_pdf(payslip, employee, company_name, company_address, output_path,
                         company_settings=None):
    cs = company_settings
    template_name = (cs.payslip_template if cs else None) or 'classic'
    renderer = PAYSLIP_TEMPLATES.get(template_name, _payslip_classic)
    return renderer(payslip, employee, company_name, company_address, output_path, cs)


# ═══════════════════════════════════════════════════════════════
#  TEMPLATE 1 — Classic  (Courier, B&W, bordered tables)
# ═══════════════════════════════════════════════════════════════

def _payslip_classic(payslip, employee, company_name, company_address, output_path, cs):
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    story = []
    d = _get_payslip_data(payslip, employee)
    c_name = (cs.company_name if cs else None) or company_name
    c_addr = (cs.company_address if cs else None) or company_address

    title_s = ParagraphStyle('t1', fontSize=14, fontName=FONT_BOLD, alignment=TA_CENTER, leading=18)
    addr_s = ParagraphStyle('a1', fontSize=8, fontName=FONT, alignment=TA_CENTER, leading=11)
    slip_s = ParagraphStyle('s1', fontSize=11, fontName=FONT_BOLD, alignment=TA_CENTER, leading=16)
    lbl = ParagraphStyle('l1', fontSize=9, fontName=FONT, leading=13)
    val = ParagraphStyle('v1', fontSize=9, fontName=FONT, leading=13)
    bv = ParagraphStyle('b1', fontSize=9, fontName=FONT_BOLD, leading=13)
    net_s = ParagraphStyle('n1', fontSize=14, fontName=FONT_BOLD, alignment=TA_CENTER)
    note_s = ParagraphStyle('no1', fontSize=9, fontName=FONT, alignment=TA_CENTER)
    words_s = ParagraphStyle('w1', fontSize=9, fontName=FONT, alignment=TA_CENTER, textColor=MUTED_COLOR)

    # Header
    logo = _safe_image(cs.logo_path if cs else None, max_width=3.5*cm, max_height=3*cm)
    htxt = [Paragraph(c_name.upper(), title_s)]
    if c_addr:
        htxt.append(Paragraph(c_addr, addr_s))
    if logo:
        ht = Table([[htxt, logo]], colWidths=[14*cm, 4*cm])
    else:
        ht = Table([[htxt]], colWidths=[18*cm])
    ht.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('ALIGN', (-1, 0), (-1, 0), 'RIGHT'),
        ('BOX', (0, 0), (-1, -1), 1, BORDER_COLOR), ('PADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(ht)
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(f"<b>PAY SLIP FOR THE MONTH OF {MONTH_SHORT[d['month']]}-{d['year']}</b>", slip_s))
    story.append(Spacer(1, 0.4*cm))

    # Employee info
    rows = [
        ['Employee Name', d['emp_name'], 'Working Days', str(d['working_days'])],
        ['Employee ID', d['emp_code'], 'LOP Days', str(d['lop_days'])],
        ['Designation', d['designation'], 'Paid Days', str(d['paid_days'])],
        ['Department', d['department'], 'Bank Name', d['bank_name']],
        ['Date Of Joining', d['doj'], 'Bank A/c No', d['bank_account']],
        ['PF Number', d['pf_number'], 'UAN Number', d['uan']],
    ]
    edata = [[Paragraph(r[0], lbl), Paragraph(r[1], val),
              Paragraph(r[2], lbl), Paragraph(r[3], val)] for r in rows]
    et = Table(edata, colWidths=[3.8*cm, 5.7*cm, 3.5*cm, 5.5*cm])
    et.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, BORDER_COLOR),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ('PADDING', (0, 0), (-1, -1), 5), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(et)
    story.append(Spacer(1, 0.4*cm))

    # Earnings & Deductions
    other_all = d['special'] + d['lta'] + d['other_earnings']
    earnings = [('Basic wage', d['basic']), ('HRA', d['hra']),
                ('Conveyance Allowances', d['conveyance']), ('Medical Allowances', d['medical']),
                ('Other Allowances', other_all), ('Total Earnings', d['gross'])]
    deductions = [('PF', d['pf']), ('Health Insurance', d['health_insurance']),
                  ('Professional Tax', d['pt']), ('TDS', d['tds']),
                  ('Total Deductions', d['total_deductions']), ('', None)]
    srows = []
    for (en, ev), (dn, dv) in zip(earnings, deductions):
        es = bv if en == 'Total Earnings' else lbl
        ds = bv if dn == 'Total Deductions' else lbl
        srows.append([Paragraph(en, es), Paragraph(fmt(ev), val),
                      Paragraph(dn, ds), Paragraph(fmt(dv) if dv is not None else '', val)])
    st = Table(srows, colWidths=[4.5*cm, 4.5*cm, 4.5*cm, 5*cm])
    st.setStyle(TableStyle([
        ('BOX', (0, 0), (1, -1), 1, BORDER_COLOR), ('BOX', (2, 0), (3, -1), 1, BORDER_COLOR),
        ('INNERGRID', (0, 0), (1, -1), 0.5, BORDER_COLOR),
        ('INNERGRID', (2, 0), (3, -1), 0.5, BORDER_COLOR),
        ('PADDING', (0, 0), (-1, -1), 5), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(st)
    story.append(Spacer(1, 0.5*cm))

    # Net box
    niw = _net_in_words(d['net'])
    nd = [[Paragraph(f"<b>Net Salary {int(d['net'])}</b>", net_s)]]
    if niw:
        nd.append([Paragraph(f"Amount In Words : <b>{niw}</b>", words_s)])
    nd.append([Paragraph('(Note: this is computer generated payslip)', note_s)])
    nt = Table(nd, colWidths=[18.5*cm])
    nt.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, BORDER_COLOR),
        ('PADDING', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(nt)
    story.append(Spacer(1, 0.6*cm))

    sb = _stamp_signature_block(cs, FONT, FONT_BOLD)
    if sb:
        story.append(sb)
    doc.build(story)
    return output_path


# ═══════════════════════════════════════════════════════════════
#  TEMPLATE 2 — Modern  (Helvetica, green accent, summary card)
#  Based on reference Zoho-style payslip
# ═══════════════════════════════════════════════════════════════

def _payslip_modern(payslip, employee, company_name, company_address, output_path, cs):
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    story = []
    d = _get_payslip_data(payslip, employee)
    c_name = (cs.company_name if cs else None) or company_name
    c_addr = (cs.company_address if cs else None) or company_address

    HF = 'Helvetica'
    HFB = 'Helvetica-Bold'
    title_s = ParagraphStyle('t2', fontSize=16, fontName=HFB, leading=20)
    addr_s = ParagraphStyle('a2', fontSize=8, fontName=HF, textColor=MUTED_COLOR, leading=11)
    month_s = ParagraphStyle('m2', fontSize=11, fontName=HF, textColor=MUTED_COLOR, alignment=TA_RIGHT)
    month_bold = ParagraphStyle('mb2', fontSize=16, fontName=HFB, alignment=TA_RIGHT)
    sec_s = ParagraphStyle('sec2', fontSize=10, fontName=HFB, textColor=BRAND_COLOR)
    lbl = ParagraphStyle('l2', fontSize=9, fontName=HF, textColor=MUTED_COLOR, leading=14)
    val = ParagraphStyle('v2', fontSize=9, fontName=HF, leading=14)
    lbl_b = ParagraphStyle('lb2', fontSize=9, fontName=HFB, leading=14)
    val_r = ParagraphStyle('vr2', fontSize=9, fontName=HF, alignment=TA_RIGHT, leading=14)
    val_rb = ParagraphStyle('vrb2', fontSize=9, fontName=HFB, alignment=TA_RIGHT, leading=14)
    big_net = ParagraphStyle('bn2', fontSize=28, fontName=HFB, textColor=TEXT_COLOR)
    net_label = ParagraphStyle('nl2', fontSize=9, fontName=HF, textColor=GREEN_ACCENT)
    note_s = ParagraphStyle('no2', fontSize=8, fontName=HF, textColor=MUTED_COLOR,
                             alignment=TA_CENTER)
    words_s = ParagraphStyle('w2', fontSize=9, fontName=HF, alignment=TA_RIGHT,
                              textColor=MUTED_COLOR)

    # ── Header: logo | company name+addr | month ──────────────
    logo = _safe_image(cs.logo_path if cs else None, max_width=2*cm, max_height=2*cm)
    left_parts = []
    if logo:
        left_parts.append(logo)
    name_addr = [Paragraph(c_name, title_s)]
    if c_addr:
        name_addr.append(Paragraph(c_addr, addr_s))
    right_parts = [
        Paragraph('Payslip For the Month', month_s),
        Paragraph(f"{MONTH_NAMES[d['month']]} {d['year']}", month_bold),
    ]

    if logo:
        h_data = [[logo, name_addr, right_parts]]
        h_table = Table(h_data, colWidths=[2.5*cm, 10.5*cm, 5.5*cm])
    else:
        h_data = [[name_addr, right_parts]]
        h_table = Table(h_data, colWidths=[13*cm, 5.5*cm])
    h_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(h_table)
    story.append(HRFlowable(width='100%', thickness=1.5, color=BRAND_COLOR))
    story.append(Spacer(1, 0.4*cm))

    # ── Employee Summary Card ─────────────────────────────────
    pay_date = datetime(d['year'], d['month'] % 12 + 1, 1).strftime('%d/%m/%Y') if d['month'] < 12 \
        else datetime(d['year'] + 1, 1, 1).strftime('%d/%m/%Y')
    summary_left = [
        [Paragraph('<b>EMPLOYEE SUMMARY</b>', sec_s), ''],
        [Paragraph('Employee Name', lbl), Paragraph(f":  {d['emp_name']}", val)],
        [Paragraph('Employee ID', lbl), Paragraph(f":  {d['emp_code']}", val)],
        [Paragraph('Pay Period', lbl), Paragraph(f":  {MONTH_NAMES[d['month']]} {d['year']}", val)],
        [Paragraph('Pay Date', lbl), Paragraph(f":  {pay_date}", val)],
    ]
    sl_table = Table(summary_left, colWidths=[4*cm, 6*cm])
    sl_table.setStyle(TableStyle([
        ('PADDING', (0, 0), (-1, -1), 4),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))

    # Net pay card (green border)
    net_amt_style = ParagraphStyle('bnet2', fontSize=22, fontName=HFB, textColor=TEXT_COLOR,
                                    alignment=TA_CENTER, leading=28)
    net_lbl_style = ParagraphStyle('nlbl2', fontSize=9, fontName=HF, textColor=GREEN_ACCENT,
                                    alignment=TA_CENTER)
    paid_style = ParagraphStyle('pd2', fontSize=9, fontName=HF, textColor=MUTED_COLOR)
    net_card_data = [
        [Paragraph(f"Rs. {int(d['net']):,}", net_amt_style)],
        [Paragraph('Total Net Pay', net_lbl_style)],
        [Spacer(1, 0.15*cm)],
        [Paragraph(f"Paid Days : {d['paid_days']}", paid_style)],
        [Paragraph(f"LOP Days  : {d['lop_days']}", paid_style)],
    ]
    nc_table = Table(net_card_data, colWidths=[7*cm])
    nc_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1.5, GREEN_ACCENT),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f9fff9')),
        ('PADDING', (0, 0), (-1, -1), 10),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))

    summary_table = Table([[sl_table, nc_table]], colWidths=[11.5*cm, 7*cm])
    summary_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.5, DOTTED_COLOR),
        ('PADDING', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 0.3*cm))

    # ── Employee detail rows ──────────────────────────────────
    detail_rows = [
        ['Designation', d['designation'], 'Department', d['department']],
        ['Date Of Joining', d['doj'], 'PF Number', d['pf_number']],
        ['Bank Name', d['bank_name'], 'Bank A/c No', d['bank_account']],
        ['UAN Number', d['uan'], '', ''],
    ]
    ddata = []
    for r in detail_rows:
        ddata.append([
            Paragraph(r[0], lbl), Paragraph(f":  {r[1]}", val),
            Paragraph(r[2], lbl), Paragraph(f":  {r[3]}" if r[2] else '', val),
        ])
    dt = Table(ddata, colWidths=[3.5*cm, 6*cm, 3.5*cm, 5.5*cm])
    dt.setStyle(TableStyle([
        ('PADDING', (0, 0), (-1, -1), 5),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(dt)
    story.append(Spacer(1, 0.4*cm))

    # ── Earnings & Deductions Table ───────────────────────────
    other_all = d['special'] + d['lta'] + d['other_earnings']
    earn_items = [('Basic', d['basic']), ('House Rent Allowance', d['hra']),
                  ('Medical Allowances', d['medical']),
                  ('Conveyance Allowances', d['conveyance']),
                  ('Other Allowances', other_all)]
    ded_items = [('Income Tax', d['tds']), ('Provident Fund', d['pf']),
                 ('Health Insurance', d['health_insurance']),
                 ('Professional Tax', d['pt'])]

    # Header row
    hdr_s = ParagraphStyle('h2', fontSize=9, fontName=HFB, textColor=TEXT_COLOR)
    hdr_r = ParagraphStyle('hr2', fontSize=9, fontName=HFB, textColor=TEXT_COLOR, alignment=TA_RIGHT)
    trows = [[Paragraph('EARNINGS', hdr_s), Paragraph('AMOUNT', hdr_r),
              Paragraph('DEDUCTIONS', hdr_s), Paragraph('AMOUNT', hdr_r)]]

    max_len = max(len(earn_items), len(ded_items))
    for i in range(max_len):
        en, ev = earn_items[i] if i < len(earn_items) else ('', None)
        dn, dv = ded_items[i] if i < len(ded_items) else ('', None)
        trows.append([
            Paragraph(en, lbl), Paragraph(f"Rs.{fmt(ev)}" if ev is not None else '', val_r),
            Paragraph(dn, lbl), Paragraph(f"Rs.{fmt(dv)}" if dv is not None else '', val_r),
        ])

    # Totals row
    trows.append([
        Paragraph('Gross Earnings', lbl_b), Paragraph(f"Rs.{fmt(d['gross'])}", val_rb),
        Paragraph('Total Deductions', lbl_b), Paragraph(f"Rs.{fmt(d['total_deductions'])}", val_rb),
    ])

    st = Table(trows, colWidths=[5.5*cm, 3.5*cm, 5*cm, 4.5*cm])
    last = len(trows) - 1
    st.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, BORDER_COLOR),
        ('LINEBELOW', (0, 0), (-1, 0), 1, DOTTED_COLOR),
        ('LINEABOVE', (0, last), (-1, last), 1, BORDER_COLOR),
        ('LINEBEFORE', (2, 0), (2, -1), 0.5, BORDER_COLOR),
        ('PADDING', (0, 0), (-1, -1), 7),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(st)
    story.append(Spacer(1, 0.4*cm))

    # ── Total Net Payable Box ─────────────────────────────────
    net_box = Table([
        [Paragraph('<b>TOTAL NET PAYABLE</b>', ParagraphStyle('tnp', fontSize=11, fontName=HFB)),
         Paragraph(f"Rs.{int(d['net']):,}.00",
                   ParagraphStyle('tnv', fontSize=16, fontName=HFB, alignment=TA_RIGHT))],
        [Paragraph('Gross Earnings - Total Deductions',
                   ParagraphStyle('tns', fontSize=8, fontName=HF, textColor=MUTED_COLOR)), ''],
    ], colWidths=[13*cm, 5.5*cm])
    net_box.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, BORDER_COLOR),
        ('PADDING', (0, 0), (-1, -1), 10),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(net_box)
    story.append(Spacer(1, 0.3*cm))

    # Amount in words
    niw = _net_in_words(d['net'])
    if niw:
        story.append(Paragraph(f"Amount In Words : <b>{niw}</b>", words_s))
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width='100%', thickness=0.5, color=MUTED_COLOR))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph('-- This is a system-generated document. --', note_s))
    story.append(Spacer(1, 0.5*cm))

    sb = _stamp_signature_block(cs, HF, HFB)
    if sb:
        story.append(sb)

    doc.build(story)
    return output_path


# ═══════════════════════════════════════════════════════════════
#  TEMPLATE 3 — Compact  (colored header band, single-page dense)
# ═══════════════════════════════════════════════════════════════

def _payslip_compact(payslip, employee, company_name, company_address, output_path, cs):
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    story = []
    d = _get_payslip_data(payslip, employee)
    c_name = (cs.company_name if cs else None) or company_name
    c_addr = (cs.company_address if cs else None) or company_address

    HF = 'Helvetica'
    HFB = 'Helvetica-Bold'
    white_s = ParagraphStyle('tw', fontSize=16, fontName=HFB, textColor=colors.white, alignment=TA_CENTER)
    white_sub = ParagraphStyle('ws', fontSize=9, fontName=HF, textColor=colors.HexColor('#c5cae9'),
                                alignment=TA_CENTER)
    white_month = ParagraphStyle('wm', fontSize=10, fontName=HFB, textColor=colors.white,
                                  alignment=TA_CENTER)
    lbl = ParagraphStyle('l3', fontSize=9, fontName=HF, textColor=TEXT_COLOR, leading=14)
    val = ParagraphStyle('v3', fontSize=9, fontName=HF, leading=14)
    lbl_b = ParagraphStyle('lb3', fontSize=9, fontName=HFB, leading=14)
    val_r = ParagraphStyle('vr3', fontSize=9, fontName=HF, alignment=TA_RIGHT, leading=14)
    val_rb = ParagraphStyle('vrb3', fontSize=9, fontName=HFB, alignment=TA_RIGHT, leading=14)
    col_h = ParagraphStyle('ch3', fontSize=9, fontName=HFB, textColor=colors.white, alignment=TA_CENTER)
    note_s = ParagraphStyle('no3', fontSize=8, fontName=HF, textColor=MUTED_COLOR, alignment=TA_CENTER)
    words_s = ParagraphStyle('w3', fontSize=9, fontName=HF, alignment=TA_CENTER, textColor=MUTED_COLOR)

    # ── Colored Header Band ───────────────────────────────────
    logo = _safe_image(cs.logo_path if cs else None, max_width=2.5*cm, max_height=2*cm)
    h_center = [Paragraph(c_name.upper(), white_s)]
    if c_addr:
        h_center.append(Paragraph(c_addr, white_sub))
    h_center.append(Paragraph(f"Payslip - {MONTH_NAMES[d['month']]} {d['year']}", white_month))

    if logo:
        hd = [[logo, h_center, '']]
        ht = Table(hd, colWidths=[3*cm, 12*cm, 3*cm])
    else:
        hd = [[h_center]]
        ht = Table(hd, colWidths=[18*cm])
    ht.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), BRAND_COLOR),
        ('PADDING', (0, 0), (-1, -1), 14),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    story.append(ht)
    story.append(Spacer(1, 0.4*cm))

    # ── Employee Info (2-column compact) ──────────────────────
    info = [
        ['Employee Name', d['emp_name'], 'Employee ID', d['emp_code']],
        ['Designation', d['designation'], 'Department', d['department']],
        ['Date Of Joining', d['doj'], 'PAN', d['pan']],
        ['Bank Name', d['bank_name'], 'Bank A/c No', d['bank_account']],
        ['PF Number', d['pf_number'], 'UAN', d['uan']],
        ['Working Days', str(d['working_days']), 'Paid Days', str(d['paid_days'])],
    ]
    idata = []
    for r in info:
        idata.append([Paragraph(r[0], lbl_b), Paragraph(r[1], val),
                       Paragraph(r[2], lbl_b), Paragraph(r[3], val)])
    it = Table(idata, colWidths=[3.5*cm, 5.5*cm, 3.5*cm, 5.5*cm])
    it.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), LIGHT_BG), ('BACKGROUND', (2, 0), (2, -1), LIGHT_BG),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d0d0d0')),
        ('PADDING', (0, 0), (-1, -1), 5), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(it)
    story.append(Spacer(1, 0.4*cm))

    # ── Earnings & Deductions ─────────────────────────────────
    other_all = d['special'] + d['lta'] + d['other_earnings']
    earnings = [('Basic Pay', d['basic']), ('HRA', d['hra']),
                ('Special Allowance', d['special']),
                ('Conveyance', d['conveyance']), ('Medical', d['medical']),
                ('LTA', d['lta']), ('Other Earnings', d['other_earnings'])]
    deductions = [('Provident Fund', d['pf']), ('Professional Tax', d['pt']),
                  ('Health Insurance', d['health_insurance']),
                  ('Income Tax (TDS)', d['tds']),
                  ('Other Deductions', d['other_deductions']), ('', 0), ('', 0)]

    srows = [[Paragraph('EARNINGS', col_h), Paragraph('AMOUNT', col_h),
              Paragraph('DEDUCTIONS', col_h), Paragraph('AMOUNT', col_h)]]
    for (en, ev), (dn, dv) in zip(earnings, deductions):
        srows.append([Paragraph(en, lbl), Paragraph(f"Rs.{fmt(ev)}" if ev else '', val_r),
                      Paragraph(dn, lbl), Paragraph(f"Rs.{fmt(dv)}" if dv else '', val_r)])
    # Totals
    total_bold_w = ParagraphStyle('gtw', fontSize=9, fontName=HFB, textColor=colors.white)
    total_val_w = ParagraphStyle('gvw', fontSize=9, fontName=HFB, textColor=colors.white, alignment=TA_RIGHT)
    srows.append([Paragraph('Gross Earnings', total_bold_w), Paragraph(f"Rs.{fmt(d['gross'])}", total_val_w),
                  Paragraph('Total Deductions', total_bold_w),
                  Paragraph(f"Rs.{fmt(d['total_deductions'])}", total_val_w)])

    st = Table(srows, colWidths=[5.5*cm, 3*cm, 5*cm, 4.5*cm])
    last = len(srows) - 1
    st.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), ACCENT_COLOR),
        ('BACKGROUND', (0, last), (-1, last), BRAND_COLOR),
        ('ROWBACKGROUNDS', (0, 1), (-1, last - 1), [colors.white, colors.HexColor('#f5f5f5')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
        ('PADDING', (0, 0), (-1, -1), 5), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(st)
    story.append(Spacer(1, 0.4*cm))

    # ── Net Salary (green box) ────────────────────────────────
    net_title_s = ParagraphStyle('nt3', fontSize=11, fontName=HF, textColor=colors.white, alignment=TA_CENTER)
    net_amt_s = ParagraphStyle('na3', fontSize=22, fontName=HFB, textColor=colors.white, alignment=TA_CENTER)
    net_words_s = ParagraphStyle('nw3', fontSize=8, fontName='Helvetica-Oblique',
                                  textColor=colors.HexColor('#c8e6c9'), alignment=TA_CENTER)

    niw = _net_in_words(d['net'])
    nd = [[Paragraph('NET SALARY PAYABLE', net_title_s)],
          [Paragraph(f"Rs. {int(d['net']):,}", net_amt_s)]]
    if niw:
        nd.append([Paragraph(niw, net_words_s)])

    nt = Table(nd, colWidths=[18*cm])
    nt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), GREEN_DARK),
        ('PADDING', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(nt)
    story.append(Spacer(1, 0.5*cm))

    sb = _stamp_signature_block(cs, HF, HFB)
    if sb:
        story.append(sb)
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph('-- This is a system-generated document. --', note_s))

    doc.build(story)
    return output_path


# Register templates
PAYSLIP_TEMPLATES = {
    'classic': _payslip_classic,
    'modern': _payslip_modern,
    'compact': _payslip_compact,
}


# ═══════════════════════════════════════════════════════════════
#  LETTER PDF  — with logo, stamp, and signature
# ═══════════════════════════════════════════════════════════════

def generate_letter_pdf(rendered_html, letter_type, reference_number,
                         employee_name, company_name, output_path,
                         company_settings=None, issued_date=None):
    """Generate letter PDF from rendered HTML content."""
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    story = []
    cs = company_settings
    HF = 'Helvetica'
    HFB = 'Helvetica-Bold'

    # ── HEADER: Logo + Company Name only ──────────────────────────
    title_style = ParagraphStyle('lt', fontSize=14, fontName=FONT_BOLD,
                                  textColor=BRAND_COLOR, alignment=TA_CENTER, leading=18)

    logo_img = _safe_image(cs.logo_path if cs else None, max_width=3.5*cm, max_height=2.5*cm)
    header_text = [Paragraph(company_name.upper(), title_style)]

    if logo_img:
        h_data = [[header_text, logo_img]]
        h_table = Table(h_data, colWidths=[13*cm, 4*cm])
    else:
        h_data = [[header_text]]
        h_table = Table(h_data, colWidths=[17*cm])
    h_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (-1, 0), (-1, 0), 'RIGHT'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(h_table)
    story.append(HRFlowable(width='100%', thickness=2, color=BRAND_COLOR))
    story.append(Spacer(1, 0.5*cm))

    # ── LETTER TYPE TITLE ─────────────────────────────────────────
    letter_names = {
        'offer_letter': 'OFFER LETTER', 'experience_letter': 'EXPERIENCE LETTER',
        'relieving_letter': 'RELIEVING LETTER', 'residence_proof': 'RESIDENCE PROOF LETTER',
        'salary_certificate': 'SALARY CERTIFICATE', 'hike_letter': 'SALARY REVISION LETTER'
    }
    story.append(Paragraph(letter_names.get(letter_type, letter_type.upper()),
                            ParagraphStyle('lt2', fontSize=13, fontName=HFB,
                                           textColor=ACCENT_COLOR, alignment=TA_CENTER)))
    story.append(Spacer(1, 0.4*cm))

    # ── BODY ──────────────────────────────────────────────────────
    import re
    text = rendered_html
    text = re.sub(r'<strong>(.*?)</strong>', r'<b>\1</b>', text)
    text = re.sub(r'<em>(.*?)</em>', r'<i>\1</i>', text)
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'<li>(.*?)</li>', r'* \1<br/>', text)
    text = re.sub(r'<tr><td>(.*?)</td><td>(.*?)</td></tr>', r'\1: \2<br/>', text)
    text = re.sub(r'<tr><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>',
                  r'\1 — \2 → \3<br/>', text)
    text = re.sub(r'<[^>]+>', '', text)

    body_style = ParagraphStyle('body', fontSize=11, leading=18, textColor=TEXT_COLOR, spaceAfter=6)
    for line in text.split('\n'):
        line = line.strip()
        if line:
            story.append(Paragraph(line, body_style))
        else:
            story.append(Spacer(1, 0.2*cm))

    story.append(Spacer(1, 0.8*cm))

    # ── STAMP + SIGNATURE BLOCK (skip for offer letters) ────────
    if letter_type != 'offer_letter':
        sb = _stamp_signature_block(cs, HF, HFB, for_letter=True)
        if sb:
            story.append(sb)
            story.append(Spacer(1, 0.3*cm))

    # ── FOOTER: Generated date, address, contact (no Ref) ──────
    display_date = issued_date.strftime('%d %B %Y') if issued_date else datetime.now().strftime('%d %B %Y')
    story.append(HRFlowable(width='100%', thickness=1, color=MUTED_COLOR))
    story.append(Spacer(1, 0.2*cm))

    footer_style = ParagraphStyle('ref', fontSize=8, textColor=MUTED_COLOR, alignment=TA_CENTER, leading=11)

    story.append(Paragraph(f"Generated: {display_date}", footer_style))

    # Company address in footer
    if cs and cs.company_address:
        story.append(Paragraph(cs.company_address, footer_style))

    # Phone | Email | Website in footer
    contact_parts = []
    if cs:
        if cs.company_phone:
            contact_parts.append(cs.company_phone)
        if cs.company_email:
            contact_parts.append(cs.company_email)
        if cs.company_website:
            contact_parts.append(cs.company_website)
    if contact_parts:
        story.append(Paragraph(' | '.join(contact_parts), footer_style))

    doc.build(story)
    return output_path


# ═══════════════════════════════════════════════════════════════
#  FORM-16 PDF
# ═══════════════════════════════════════════════════════════════

def generate_form16_pdf(employee, tax_summary, financial_year, company_name,
                         company_pan, company_tan, output_path,
                         company_settings=None):
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    story = []
    cs = company_settings

    title_style = ParagraphStyle('t', fontSize=16, fontName='Helvetica-Bold',
                                  textColor=BRAND_COLOR, alignment=TA_CENTER)
    sub_style = ParagraphStyle('s', fontSize=11, textColor=MUTED_COLOR, alignment=TA_CENTER)
    label_style = ParagraphStyle('l', fontSize=9, fontName='Helvetica-Bold')
    value_style = ParagraphStyle('v', fontSize=9)

    logo_img = _safe_image(cs.logo_path if cs else None, max_width=3.5*cm, max_height=2.5*cm)
    # Header: title row (with logo on right if available) + subtitle on separate line
    if logo_img:
        h_table = Table([[Paragraph('FORM 16', title_style), logo_img]],
                        colWidths=[14*cm, 4*cm])
        h_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN',  (1, 0), (1, 0), 'RIGHT'),
        ]))
        story.append(h_table)
    else:
        story.append(Paragraph('FORM 16', title_style))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph(f'Certificate of Tax Deducted at Source — {financial_year}', sub_style))

    story.append(HRFlowable(width='100%', thickness=2, color=BRAND_COLOR))
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph('PART A - Employer Details', ParagraphStyle('pa', fontSize=11,
                 fontName='Helvetica-Bold', textColor=ACCENT_COLOR)))
    story.append(Spacer(1, 0.2*cm))
    for row in [['Employer Name', company_name], ['Employer PAN', company_pan],
                ['Employer TAN', company_tan], ['Employee Name', employee.full_name],
                ['Employee PAN', employee.pan or 'Not Provided'], ['UAN', employee.uan or '-']]:
        t = Table([[Paragraph(row[0], label_style), Paragraph(row[1], value_style)]],
                  colWidths=[7*cm, 11*cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), LIGHT_BG),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(t)
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph('PART B - Tax Computation (New Regime FY 2024-25)',
                            ParagraphStyle('pb', fontSize=11, fontName='Helvetica-Bold',
                                           textColor=ACCENT_COLOR)))
    story.append(Spacer(1, 0.2*cm))
    nr = tax_summary['new_regime']
    part_b = [
        ['Gross Salary', fmt(nr['gross'])], ['Less: Standard Deduction', fmt(nr['standard_deduction'])],
        ['Taxable Income', fmt(nr['taxable_income'])], ['Income Tax', fmt(nr['tax_before_cess'])],
        ['Rebate u/s 87A', fmt(nr['rebate_87a'])],
        ['Health & Education Cess (4%)', fmt(nr['cess'])],
        ['Total Tax Payable', fmt(nr['total_tax'])],
        ['TDS Already Deducted', fmt(tax_summary['total_tds_deducted'])],
        ['Balance TDS / Refund', fmt(nr['balance_tds'])],
    ]
    rows = [[Paragraph('Particulars', ParagraphStyle('ph', fontSize=9, fontName='Helvetica-Bold',
              textColor=colors.white)),
              Paragraph('Amount (Rs.)', ParagraphStyle('pv', fontSize=9, fontName='Helvetica-Bold',
              textColor=colors.white, alignment=TA_RIGHT))]]
    for row in part_b:
        rows.append([Paragraph(row[0], value_style),
                     Paragraph(row[1], ParagraphStyle('rv', fontSize=9, alignment=TA_RIGHT))])
    t = Table(rows, colWidths=[13*cm, 5.5*cm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), BRAND_COLOR),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e0e0e0')),
        ('PADDING', (0, 0), (-1, -1), 7),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('BACKGROUND', (0, -3), (-1, -1), GREEN_BG),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.6*cm))

    sb = _stamp_signature_block(cs, 'Helvetica', 'Helvetica-Bold')
    if sb:
        story.append(sb)
        story.append(Spacer(1, 0.3*cm))

    story.append(HRFlowable(width='100%', thickness=1, color=MUTED_COLOR))
    story.append(Paragraph(f"This is a computer-generated Form 16. | {company_name}",
                            ParagraphStyle('f', fontSize=8, textColor=MUTED_COLOR, alignment=TA_CENTER)))

    doc.build(story)
    return output_path
