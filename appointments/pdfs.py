"""PDF documents for one appointment: prescription and bill/receipt (ReportLab)."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0b2545")
TEAL = colors.HexColor("#0f9d8a")
LIGHT = colors.HexColor("#f1f6fb")


def _doc(buffer, title):
    return SimpleDocTemplate(buffer, pagesize=A4, title=title,
                             leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)


def _header(styles, heading, number, appt):
    return [
        Paragraph(f"<font color='#0b2545'><b>HealthCare</b></font> &middot; {escape(heading)}", styles["Title"]),
        Paragraph(f"Reference: <b>{escape(number)}</b> &middot; Issued {timezone.localtime():%d %b %Y, %I:%M %p}",
                  styles["Normal"]),
        Spacer(1, 8),
        Paragraph(f"<b>Doctor:</b> {escape(appt.doctor.name)} ({escape(appt.doctor.specialization.name)}) "
                  f"&middot; Reg. {escape(appt.doctor.license_no)}", styles["Normal"]),
        Paragraph(f"<b>Patient:</b> {escape(appt.booked_for)} &middot; <b>Visit:</b> "
                  f"{appt.slot.date:%d %b %Y} at {appt.slot.start_time:%I:%M %p}", styles["Normal"]),
        Spacer(1, 12),
    ]


def _table(data, widths):
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c4d4")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT])]))
    return table


def prescription_pdf(appt):
    """Prescription for a completed visit. Returns bytes."""
    styles = getSampleStyleSheet()
    cell = styles["BodyText"]
    record = appt.record
    buffer = BytesIO()
    story = _header(styles, "Prescription", f"RX-{appt.pk:06d}", appt)
    if record.diagnosis:
        story.append(Paragraph(f"<b>Diagnosis:</b> {escape(record.diagnosis)}", styles["Normal"]))
        story.append(Spacer(1, 8))
    items = list(record.items.all())
    if items:
        data = [["#", "Medicine", "Dosage", "Frequency", "Duration"]]
        for i, item in enumerate(items, 1):
            data.append([str(i), Paragraph(escape(item.medicine), cell), escape(item.dosage or "-"),
                         escape(item.frequency or "-"), escape(item.duration or "-")])
        story.append(_table(data, [10 * mm, 70 * mm, 30 * mm, 42 * mm, 26 * mm]))
    elif record.prescription:
        story.append(Paragraph(escape(record.prescription).replace("\n", "<br/>"), styles["Normal"]))
    else:
        story.append(Paragraph("No medicines prescribed for this visit.", styles["Normal"]))
    if record.notes:
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"<b>Doctor's instructions:</b> {escape(record.notes)}".replace("\n", "<br/>"), styles["Normal"]))
    story += [Spacer(1, 24), Paragraph("Signature of doctor: ____________________", styles["Normal"]),
              Spacer(1, 8), Paragraph("Educational document. Follow the doctor's advice and consult again if symptoms persist.",
                                      styles["Italic"])]
    _doc(buffer, "Prescription").build(story)
    return buffer.getvalue()


def bill_pdf(appt):
    """Bill / receipt for one appointment. Returns bytes."""
    styles = getSampleStyleSheet()
    bill = appt.bill
    buffer = BytesIO()
    story = _header(styles, "Bill and Receipt", bill.number, appt)
    data = [["Description", "Amount (Rs.)"],
            ["Consultation fee", f"{bill.consultation_fee:.2f}"]]
    if bill.extra_amount:
        data.append([bill.extra_description or "Additional charges", f"{bill.extra_amount:.2f}"])
    data.append(["Total", f"{bill.total:.2f}"])
    table = _table(data, [130 * mm, 40 * mm])
    table.setStyle(TableStyle([("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                               ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
    story.append(table)
    story.append(Spacer(1, 12))
    if bill.is_paid:
        status = f"PAID via {bill.get_payment_mode_display()}"
        if bill.paid_at:
            status += f" on {timezone.localtime(bill.paid_at):%d %b %Y}"
    else:
        status = "PAYMENT PENDING"
    story.append(Paragraph(f"<b>Payment status:</b> {escape(status)}", styles["Normal"]))
    if appt.booked_by_operator_id:
        story.append(Spacer(1, 6))
        story.append(Paragraph(f"Booked through a CSC operator. Consent recorded: {'Yes' if appt.consent_given else 'No'}.",
                               styles["Italic"]))
    _doc(buffer, "Bill").build(story)
    return buffer.getvalue()
