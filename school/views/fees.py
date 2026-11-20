from decimal import Decimal
from io import BytesIO
import unicodedata
from xml.sax.saxutils import escape

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.dateparse import parse_date

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..decorators import roles_required
from ..forms import FeePaymentForm
from ..access import is_school_admin
from ..models import FeePayment
from ..view_helpers import FINANCE_ROLES, page_for_request
from apps.operations.services import record_activity
from apps.finance.services import record_payment


@roles_required(*FINANCE_ROLES)
def fee_list(request):
    payments, query, selected_date = _filtered_fee_payments(request)
    context = {
        "page_obj": page_for_request(request, payments),
        "query": query,
        "selected_date": selected_date,
        "total_collected": payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00"),
        "can_view_student_profiles": is_school_admin(request.user),
    }
    return render(request, "school/fee_list.html", context)


def _filtered_fee_payments(request):
    payments = FeePayment.objects.select_related("student", "recorded_by")
    query = request.GET.get("q", "").strip()
    selected_date = request.GET.get("date", "").strip()
    parsed_date = parse_date(selected_date) if selected_date else None
    if query:
        payments = payments.filter(
            Q(receipt_number__icontains=query)
            | Q(student__admission_number__icontains=query)
            | Q(student__first_name__icontains=query)
            | Q(student__last_name__icontains=query)
        )
    if parsed_date:
        payments = payments.filter(payment_date=parsed_date)
    else:
        selected_date = ""
    return payments, query, selected_date


@roles_required(*FINANCE_ROLES)
def fee_create(request):
    form = FeePaymentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                student_fee = form.cleaned_data.get("student_fee")
                if student_fee:
                    payment = record_payment(
                        student_fee_id=student_fee.pk,
                        amount=form.cleaned_data["amount"],
                        payment_date=form.cleaned_data["payment_date"],
                        method=form.cleaned_data["method"],
                        recorded_by=request.user,
                        note=form.cleaned_data["note"],
                    )
                else:
                    payment = form.save(commit=False)
                    payment.recorded_by = request.user
                    payment.save()
                record_activity(actor=request.user, action="fee_payment.created", instance=payment)
        except ValidationError as error:
            form.add_error(None, error)
            return render(
                request,
                "school/form.html",
                {"form": form, "title": "Record a payment", "eyebrow": "Fee collection", "cancel_url": "fees"},
            )
        messages.success(request, f"Payment recorded. Receipt {payment.receipt_number}.")
        return redirect("fees")
    return render(
        request,
        "school/form.html",
        {"form": form, "title": "Record a payment", "eyebrow": "Fee collection", "cancel_url": "fees"},
    )


@roles_required(*FINANCE_ROLES)
def fee_report_pdf(request):
    payments, query, selected_date = _filtered_fee_payments(request)
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="EduSphere fee collection report",
        pageCompression=0,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EduSphereTitle",
        parent=styles["Title"],
        alignment=TA_LEFT,
        textColor=colors.HexColor("#1A120E"),
        fontName="Helvetica-Bold",
    )
    rows = [["Receipt", "Admission no.", "Student", "Fee type", "Date", "Method", "Amount (INR)"]]
    for payment in payments.iterator(chunk_size=500):
        rows.append(
            [
                _pdf_text(payment.receipt_number),
                _pdf_text(payment.student.admission_number),
                _pdf_text(payment.student.full_name),
                _pdf_text(payment.fee_type),
                payment.payment_date.strftime("%d %b %Y"),
                payment.get_method_display(),
                f"{payment.amount:,.2f}",
            ]
        )
    total = payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    rows.append(["", "", "", "", "", "Total", f"{total:,.2f}"])

    table = Table(rows, repeatRows=1, colWidths=[43 * mm, 31 * mm, 44 * mm, 38 * mm, 26 * mm, 29 * mm, 29 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3A2418")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#D5C4AE")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("LEADING", (0, 0), (-1, -1), 11),
                ("GRID", (0, 0), (-1, -2), 0.35, colors.HexColor("#C8D4EA")),
                ("BACKGROUND", (0, 1), (-1, -2), colors.white),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#1A120E")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#6B4A2E")),
                ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    subtitle = "EduSphere - Fee collection report"
    if selected_date:
        subtitle += f" · {selected_date}"
    if query:
        subtitle += f" · Search: {query}"
    document.build(
        [
            Paragraph("Fee collection", title_style),
            Paragraph(escape(_pdf_text(subtitle)), styles["Normal"]),
            Spacer(1, 6 * mm),
            table,
        ]
    )
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="edusphere-fee-report.pdf"'
    return response


def _pdf_text(value):
    return unicodedata.normalize("NFKD", str(value)).encode("ascii", "replace").decode("ascii")
