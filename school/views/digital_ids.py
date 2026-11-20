from base64 import b64decode
from io import BytesIO
import unicodedata

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Prefetch, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.academics.models import AcademicSession
from apps.operations.services import record_activity
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

from ..access import is_school_admin, is_super_admin
from ..decorators import roles_required
from ..forms import InstitutionProfileForm
from ..id_cards import (
    ADMIN_CARD_ROLE,
    digital_id_status,
    get_or_issue_digital_id,
    identity_for_card,
    update_digital_id_identity,
    profile_photo_for_card,
    qr_code_data_uri,
    role_label_for_user,
)
from ..models import Department, DigitalIDCard, InstitutionProfile, Student, User
from ..rate_limits import consume_digital_id_verification_request
from ..view_helpers import ADMIN_ROLES, page_for_request


def _institution_profile():
    return InstitutionProfile.objects.filter(singleton_key="default").first() or InstitutionProfile(
        name="EduSphere Academy"
    )


def _no_store(response):
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


@roles_required(User.Role.SUPER_ADMIN)
def digital_id_list(request):
    query = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "").strip()
    grade_filter = request.GET.get("grade", "").strip()
    section_filter = request.GET.get("section", "").strip()
    department_filter = request.GET.get("department", "").strip()
    session_filter = request.GET.get("session", "").strip()

    grades = list(Student.objects.exclude(grade="").values_list("grade", flat=True).distinct().order_by("grade"))
    sections = list(Student.objects.exclude(section="").values_list("section", flat=True).distinct().order_by("section"))
    departments = Department.objects.order_by("name")
    sessions = AcademicSession.objects.order_by("-start_date")
    department_ids = {str(department.pk) for department in departments}
    session_ids = {str(session.pk) for session in sessions}
    role_values = {value for value, _ in User.Role.choices}
    role_values.add(ADMIN_CARD_ROLE)

    users = User.objects.order_by("last_name", "first_name", "username").prefetch_related(
        Prefetch(
            "digital_id_cards",
            queryset=DigitalIDCard.objects.order_by("-issued_at"),
            to_attr="loaded_digital_id_cards",
        )
    )
    if query:
        users = users.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
        )
    if role_filter == ADMIN_CARD_ROLE:
        users = users.filter(is_staff=True, is_superuser=False).exclude(
            role__in=[User.Role.SCHOOL_ADMIN, User.Role.SUPER_ADMIN]
        )
    elif role_filter in role_values:
        if role_filter == User.Role.SUPER_ADMIN:
            users = users.filter(Q(role=role_filter) | Q(is_superuser=True))
        else:
            users = users.filter(role=role_filter, is_superuser=False)
    else:
        role_filter = ""
    if grade_filter in grades:
        users = users.filter(student_profile__grade=grade_filter)
    else:
        grade_filter = ""
    if section_filter in sections:
        users = users.filter(student_profile__section=section_filter)
    else:
        section_filter = ""
    if department_filter in department_ids:
        users = users.filter(employee_profile__department_id=department_filter)
    else:
        department_filter = ""
    if session_filter in session_ids:
        users = users.filter(digital_id_cards__session_id=session_filter).distinct()
    else:
        session_filter = ""

    page_obj = page_for_request(request, users)
    rows = []
    for user in page_obj.object_list:
        cards = user.loaded_digital_id_cards
        if session_filter:
            cards = [card for card in cards if str(card.session_id) == session_filter]
        card = cards[0] if cards else None
        status = digital_id_status(card)[1] if card else "Not issued"
        rows.append(
            {
                "user": user,
                "card": card,
                "status": status,
                "role_label": role_label_for_user(user),
            }
        )
    return render(
        request,
        "school/digital_id_list.html",
        {
            "page_obj": page_obj,
            "rows": rows,
            "query": query,
            "role_choices": [*User.Role.choices, (ADMIN_CARD_ROLE, "Admin")],
            "role_filter": role_filter,
            "grades": grades,
            "grade_filter": grade_filter,
            "sections": sections,
            "section_filter": section_filter,
            "departments": departments,
            "department_filter": department_filter,
            "sessions": sessions,
            "session_filter": session_filter,
        },
    )


@login_required
def digital_id_card(request, user_id=None):
    target_user = request.user
    if user_id is not None and user_id != request.user.pk:
        if not is_super_admin(request.user):
            raise PermissionDenied
        target_user = get_object_or_404(User, pk=user_id)

    card = DigitalIDCard.objects.filter(user=target_user).order_by("-issued_at").first()

    status = digital_id_status(card) if card else ("not_issued", "Not issued")
    institution = _institution_profile()
    current_session = AcademicSession.objects.filter(is_current=True).first()
    display_session = card.session if card else current_session
    needs_renewal = bool(card and current_session and card.session_id != current_session.pk)
    identity = identity_for_card(card) if card else None
    verification_url = ""
    qr_data = ""
    photo_url = ""
    if card:
        verification_url = request.build_absolute_uri(
            reverse("digital_id_verify", args=[card.token])
        )
        qr_data = qr_code_data_uri(verification_url)
        if status[0] == "valid" and identity and identity["photo"]:
            photo_url = reverse("digital_id_photo", args=[card.token])

    can_view_sensitive = (
        target_user == request.user
        or is_school_admin(request.user)
        or request.user.has_perm("school.view_digital_id_sensitive_details")
    )
    response = render(
        request,
        "school/digital_id_card.html",
        {
            "card": card,
            "status": status[0],
            "status_label": status[1],
            "institution": institution,
            "identity": identity,
            "display_name": target_user.get_full_name() or target_user.username,
            "session_name": display_session.name if display_session else "",
            "verification_url": verification_url,
            "qr_data": qr_data,
            "photo_url": photo_url,
            "can_view_sensitive": can_view_sensitive,
            "can_manage_cards": is_super_admin(request.user),
            "can_manage_settings": is_school_admin(request.user),
            "target_user_id": target_user.pk,
            "needs_renewal": needs_renewal,
        },
    )
    return _no_store(response)


@login_required
def digital_id_pdf(request, user_id=None):
    target_user = request.user
    if user_id is not None and user_id != request.user.pk:
        if not is_super_admin(request.user):
            raise PermissionDenied
        target_user = get_object_or_404(User, pk=user_id)

    card = (
        DigitalIDCard.objects.select_related("user", "session")
        .filter(user=target_user)
        .order_by("-issued_at")
        .first()
    )
    if card is None:
        raise Http404

    identity = identity_for_card(card)
    institution = _institution_profile()
    can_view_sensitive = (
        target_user == request.user
        or is_school_admin(request.user)
        or request.user.has_perm("school.view_digital_id_sensitive_details")
    )
    verification_url = request.build_absolute_uri(reverse("digital_id_verify", args=[card.token]))
    qr_data = qr_code_data_uri(verification_url)
    qr_image = ImageReader(BytesIO(b64decode(qr_data.partition(",")[2])))
    width, height = 85.6 * mm, 54 * mm
    buffer = BytesIO()
    document = canvas.Canvas(buffer, pagesize=(width, height), pageCompression=1)
    espresso = colors.HexColor("#1A120E")
    mocha = colors.HexColor("#3A2418")
    taupe = colors.HexColor("#A88462")
    beige = colors.HexColor("#D5C4AE")

    document.setFillColor(mocha)
    document.rect(0, 0, width, height, stroke=0, fill=1)
    document.setFillColor(espresso)
    document.roundRect(2 * mm, 2 * mm, width - 4 * mm, height - 4 * mm, 2 * mm, stroke=0, fill=1)
    if institution.logo:
        _draw_id_image(document, institution.logo, 4 * mm, 43 * mm, 8 * mm, 8 * mm)
    else:
        document.setFillColor(taupe)
        document.setFont("Helvetica-Bold", 12)
        document.drawCentredString(8 * mm, 46 * mm, "E")

    document.setFillColor(beige)
    document.setFont("Helvetica-Bold", 8)
    document.drawString(14 * mm, 48 * mm, _pdf_text(institution.name)[:48])
    document.setFillColor(taupe)
    document.setFont("Helvetica", 5.5)
    document.drawString(14 * mm, 44.5 * mm, "OFFICIAL IDENTITY CARD")

    if identity["photo"]:
        _draw_id_image(document, identity["photo"], 4 * mm, 15 * mm, 19 * mm, 25 * mm)
    else:
        document.setFillColor(mocha)
        document.roundRect(4 * mm, 15 * mm, 19 * mm, 25 * mm, 1.5 * mm, stroke=0, fill=1)
        document.setFillColor(taupe)
        document.setFont("Helvetica-Bold", 18)
        document.drawCentredString(
            13.5 * mm,
            25 * mm,
            _pdf_text(identity["name"][:1].upper()),
        )

    document.setFillColor(beige)
    document.setFont("Helvetica-Bold", 9)
    document.drawString(26 * mm, 37 * mm, _pdf_text(identity["name"])[:42])
    document.setFillColor(taupe)
    document.setFont("Helvetica", 6)
    document.drawString(26 * mm, 33 * mm, _pdf_text(identity["subtitle"])[:48])

    detail_rows = [
        (identity["identifier_label"], identity["identifier"]),
        (identity["group_label"], identity["group"]),
        ("Academic year", identity["academic_year"]),
    ]
    if can_view_sensitive:
        detail_rows.extend(
            [
                ("Official email", identity["email"]),
                ("Contact", identity["phone"]),
            ]
        )
    y = 28.5 * mm
    document.setFont("Helvetica", 5.3)
    for label, value in detail_rows:
        if label and value:
            document.setFillColor(taupe)
            document.drawString(26 * mm, y, f"{_pdf_text(label)}:")
            document.setFillColor(beige)
            document.drawString(42 * mm, y, _pdf_text(value)[:48])
            y -= 3.5 * mm

    status_label = digital_id_status(card)[1]
    document.setFillColor(taupe)
    document.setFont("Helvetica", 5)
    document.drawString(4 * mm, 8.5 * mm, f"Card no. {_pdf_text(card.card_number)}")
    document.drawRightString(width - 4 * mm, 8.5 * mm, f"Status: {_pdf_text(status_label)}")
    document.setFillColor(beige)
    document.drawString(4 * mm, 5 * mm, f"Valid through {card.valid_until:%d %b %Y}")
    document.showPage()

    document.setFillColor(espresso)
    document.rect(0, 0, width, height, stroke=0, fill=1)
    document.setFillColor(beige)
    document.setFont("Helvetica-Bold", 9)
    document.drawString(5 * mm, 47 * mm, _pdf_text(institution.name)[:48])
    document.setFillColor(taupe)
    document.setFont("Helvetica-Bold", 6)
    document.drawString(5 * mm, 42 * mm, "SCAN TO VERIFY THIS CARD")
    document.setFont("Helvetica", 5.5)
    instructions = [
        "Scan the QR code and confirm the card status.",
        "Accept this identity only when it verifies as valid.",
    ]
    for index, line in enumerate(instructions):
        document.drawString(5 * mm, (37 - index * 4) * mm, line)
    contact_details = [
        ("Institution", institution.contact_phone),
        ("Emergency", institution.emergency_phone),
        ("Email", institution.email),
        ("Address", institution.address),
    ]
    y = 26 * mm
    document.setFont("Helvetica", 5.2)
    contact_lines = []
    for label, value in contact_details:
        if value:
            clean_value = _pdf_text(value).replace("\n", " ").replace("\r", " ")
            text = f"{label}: {clean_value}"
            contact_lines.extend(simpleSplit(text, "Helvetica", 5.2, 54 * mm))
    if len(contact_lines) > 5:
        contact_lines = contact_lines[:5]
        contact_lines[-1] = f"{contact_lines[-1][:45]}..."
    for line in contact_lines:
        document.drawString(5 * mm, y, line)
        y -= 2.7 * mm
    document.drawImage(qr_image, 61 * mm, 17 * mm, width=20 * mm, height=20 * mm)
    document.setStrokeColor(taupe)
    document.line(5 * mm, 8 * mm, 34 * mm, 8 * mm)
    document.setFillColor(beige)
    document.setFont("Helvetica-Bold", 5.5)
    document.drawString(5 * mm, 5 * mm, _pdf_text(institution.authorized_signatory or "Authorized signature")[:40])
    document.setFillColor(taupe)
    document.setFont("Helvetica", 5)
    document.drawRightString(
        width - 5 * mm,
        5 * mm,
        f"Issued {card.issued_at:%d %b %Y} - Valid through {card.valid_until:%d %b %Y}",
    )
    document.showPage()
    document.save()

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{card.card_number}.pdf"'
    return _no_store(response)


@login_required
@require_POST
def digital_id_issue(request, user_id=None):
    target_user = request.user
    if user_id is not None and user_id != request.user.pk:
        if not is_super_admin(request.user):
            raise PermissionDenied
        target_user = get_object_or_404(User, pk=user_id)

    latest_card = DigitalIDCard.objects.filter(user=target_user).order_by("-issued_at").first()
    if (
        target_user == request.user
        and latest_card
        and latest_card.revoked_at
        and not is_school_admin(request.user)
    ):
        raise PermissionDenied

    try:
        card, created = get_or_issue_digital_id(target_user, issued_by=request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        if user_id is None:
            return redirect("digital_id_card")
        return redirect("digital_id_user_card", user_id=target_user.pk)

    if created:
        record_activity(
            actor=request.user,
            action="digital_id.issued",
            instance=card,
            description="Digital ID issued for the current academic session.",
        )
        messages.success(request, f"A digital ID was issued for {target_user}.")
    else:
        messages.info(request, "The account already has a current digital ID.")
    if user_id is None:
        return redirect("digital_id_card")
    return redirect("digital_id_user_card", user_id=target_user.pk)


@roles_required(User.Role.SUPER_ADMIN)
@require_POST
def digital_id_revoke(request, card_id):
    card = get_object_or_404(DigitalIDCard.objects.select_related("user"), pk=card_id)
    if card.revoked_at is None:
        card.revoked_at = timezone.now()
        card.save(update_fields=["revoked_at"])
        record_activity(
            actor=request.user,
            action="digital_id.revoked",
            instance=card,
            description="Digital ID revoked by an authorized administrator.",
        )
        messages.success(request, f"Digital ID {card.card_number} was revoked.")
    return redirect("digital_id_user_card", user_id=card.user_id)


@roles_required(User.Role.SUPER_ADMIN)
@require_POST
@transaction.atomic
def digital_id_update(request, card_id):
    card = get_object_or_404(
        DigitalIDCard.objects.select_for_update().select_related("user", "session"),
        pk=card_id,
    )
    if digital_id_status(card)[0] != "valid":
        messages.error(request, "Only a valid digital ID can be updated.")
        return redirect("digital_id_user_card", user_id=card.user_id)

    changed_fields = update_digital_id_identity(card)
    if changed_fields:
        record_activity(
            actor=request.user,
            action="digital_id.identity_updated",
            instance=card,
            description="Digital ID information was explicitly updated from the linked profile.",
            metadata={"changed_fields": changed_fields},
        )
        messages.success(request, "The digital ID information was updated.")
    else:
        messages.info(request, "The digital ID already matches the linked profile.")
    return redirect("digital_id_user_card", user_id=card.user_id)


@roles_required(*ADMIN_ROLES)
def digital_id_settings(request):
    profile = InstitutionProfile.objects.filter(singleton_key="default").first()
    if profile is None:
        profile = InstitutionProfile(name="EduSphere Academy")
    form = InstitutionProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        profile = form.save()
        record_activity(
            actor=request.user,
            action="digital_id.institution_updated",
            instance=profile,
            description="Institution ID-card settings updated.",
        )
        messages.success(request, "Institution ID-card details were updated.")
        return redirect("digital_id_settings")
    return render(
        request,
        "school/form.html",
        {
            "form": form,
            "title": "Digital ID settings",
            "eyebrow": "Institution details",
            "cancel_url": "digital_id_list",
        },
    )


def _verification_context(card, status, status_label, request):
    context = {
        "card": card,
        "status": status,
        "status_label": status_label,
        "institution": _institution_profile(),
        "identity": None,
        "photo_url": "",
        "can_view_sensitive": False,
    }
    if card is None or status != "valid":
        return context

    identity = identity_for_card(card)
    is_student = not card.user.is_superuser and card.user.role == User.Role.STUDENT
    employee = not card.user.is_superuser and card.user.role in {User.Role.TEACHER, User.Role.STAFF}
    student = Student.objects.filter(user=card.user).first() if is_student else None
    context["identity"] = {
        "name": identity["name"],
        "role": identity["role"],
        "identifier": identity["identifier"] if student else "",
        "subtitle": identity["subtitle"] if employee else "",
        "group": identity["group"] if student else "",
        "academic_year": identity["academic_year"] if student else "",
    }
    if student and profile_photo_for_card(card):
        context["photo_url"] = reverse("digital_id_photo", args=[card.token])
    context["can_view_sensitive"] = request.user.is_authenticated and (
        is_school_admin(request.user)
        or request.user.has_perm("school.view_digital_id_sensitive_details")
    )
    if context["can_view_sensitive"]:
        context["sensitive_details"] = identity
    return context


def digital_id_verify(request, token):
    allowed, retry_after = consume_digital_id_verification_request(request)
    if not allowed:
        response = render(
            request,
            "school/digital_id_verify.html",
            _verification_context(None, "rate_limited", "Too many requests", request),
            status=429,
        )
        response["Retry-After"] = str(retry_after)
        return _no_store(response)

    card = (
        DigitalIDCard.objects.select_related("user", "session")
        .filter(token=token)
        .first()
    )
    if card is None:
        response = render(
            request,
            "school/digital_id_verify.html",
            _verification_context(None, "invalid", "Invalid ID", request),
            status=404,
        )
        return _no_store(response)

    status, status_label = digital_id_status(card)
    response = render(
        request,
        "school/digital_id_verify.html",
        _verification_context(card, status, status_label, request),
    )
    return _no_store(response)


def digital_id_photo(request, token):
    allowed, retry_after = consume_digital_id_verification_request(request)
    if not allowed:
        response = HttpResponse("Too many verification requests.", status=429)
        response["Retry-After"] = str(retry_after)
        return _no_store(response)

    card = (
        DigitalIDCard.objects.select_related("user", "session")
        .filter(token=token)
        .first()
    )
    if card is None or digital_id_status(card)[0] != "valid":
        raise Http404
    is_student = not card.user.is_superuser and card.user.role == User.Role.STUDENT
    can_view_employee_photo = request.user.is_authenticated and (
        request.user == card.user
        or is_school_admin(request.user)
        or request.user.has_perm("school.view_digital_id_sensitive_details")
    )
    if not is_student and not can_view_employee_photo:
        raise Http404
    photo = profile_photo_for_card(card)
    if not photo:
        raise Http404

    content_types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    extension = photo.name.rsplit(".", 1)[-1].lower()
    response = FileResponse(
        photo.open("rb"),
        content_type=content_types.get(extension, "application/octet-stream"),
    )
    response["X-Content-Type-Options"] = "nosniff"
    return _no_store(response)


def _draw_id_image(document, image_field, x, y, width, height):
    with image_field.open("rb") as image_file:
        document.drawImage(
            ImageReader(image_file),
            x,
            y,
            width=width,
            height=height,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )


def _pdf_text(value):
    return unicodedata.normalize("NFKD", str(value)).encode("ascii", "replace").decode("ascii")
