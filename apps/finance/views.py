from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from school.decorators import roles_required
from school.models import User
from school.view_helpers import FINANCE_ROLES, page_for_request

from .forms import FeeCategoryForm, FeeStructureForm, StudentFeeForm
from .models import FeeCategory, FeeStructure, StudentFee


@roles_required(*FINANCE_ROLES)
def finance_index(request):
    return redirect("finance:category_list")


@roles_required(*FINANCE_ROLES)
def category_list(request):
    return _list(request, FeeCategory.objects.all(), "Fee categories", "finance:category_create", "finance:category_edit", "finance:category_delete", ["Code", "Category", "Status"], lambda obj: [obj.code, obj.name, "Active" if obj.is_active else "Inactive"])


@roles_required(*FINANCE_ROLES)
def category_create(request):
    return _create(request, FeeCategoryForm, "Add fee category", "finance:category_list")


@roles_required(*FINANCE_ROLES)
def category_edit(request, pk):
    return _edit(request, pk, FeeCategory, FeeCategoryForm, "Edit fee category", "finance:category_list")


@roles_required(*FINANCE_ROLES)
def category_delete(request, pk):
    return _delete(request, pk, FeeCategory, "fee category", "finance:category_list")


@roles_required(*FINANCE_ROLES)
def structure_list(request):
    return _list(request, FeeStructure.objects.select_related("session", "classroom", "category").all(), "Fee structures", "finance:structure_create", "finance:structure_edit", "finance:structure_delete", ["Category", "Class", "Session", "Amount", "Due"], lambda obj: [obj.category.name, obj.classroom.name, obj.session.name, f"₹{obj.amount:,.2f}", obj.due_date.strftime("%d %b %Y")])


@roles_required(*FINANCE_ROLES)
def structure_create(request):
    return _create(request, FeeStructureForm, "Add fee structure", "finance:structure_list")


@roles_required(*FINANCE_ROLES)
def structure_edit(request, pk):
    return _edit(request, pk, FeeStructure, FeeStructureForm, "Edit fee structure", "finance:structure_list")


@roles_required(*FINANCE_ROLES)
def structure_delete(request, pk):
    return _delete(request, pk, FeeStructure, "fee structure", "finance:structure_list")


@roles_required(*FINANCE_ROLES)
def student_fee_list(request):
    return _list(request, StudentFee.objects.select_related("student", "fee_structure", "fee_structure__category").all(), "Student fee assignments", "finance:student_fee_create", "finance:student_fee_edit", "finance:student_fee_delete", ["Student", "Fee", "Due", "Paid", "Balance", "Status"], lambda obj: [str(obj.student), obj.fee_structure.category.name, f"₹{obj.total_due:,.2f}", f"₹{obj.amount_paid:,.2f}", f"₹{obj.balance_due:,.2f}", obj.status.title()])


@roles_required(*FINANCE_ROLES)
def student_fee_create(request):
    return _create(request, StudentFeeForm, "Assign fee", "finance:student_fee_list")


@roles_required(*FINANCE_ROLES)
def student_fee_edit(request, pk):
    return _edit(request, pk, StudentFee, StudentFeeForm, "Edit fee assignment", "finance:student_fee_list")


@roles_required(*FINANCE_ROLES)
def student_fee_delete(request, pk):
    return _delete(request, pk, StudentFee, "student fee assignment", "finance:student_fee_list")


def _list(request, objects, title, add_url, edit_url, delete_url, columns, row_values):
    query = request.GET.get("q", "").strip()
    if query:
        search = Q()
        field_names = {field.name for field in objects.model._meta.get_fields()}
        for field_name in ("name", "code"):
            if field_name in field_names:
                search |= Q(**{f"{field_name}__icontains": query})
        if hasattr(objects.model, "student"):
            search |= Q(student__first_name__icontains=query) | Q(student__last_name__icontains=query)
        if search.children:
            objects = objects.filter(search)
    page_obj = page_for_request(request, objects)
    rows = [{"pk": obj.pk, "values": row_values(obj)} for obj in page_obj]
    return render(request, "apps/resource_list.html", {"title": title, "query": query, "columns": columns, "rows": rows, "page_obj": page_obj, "add_url": add_url, "edit_url": edit_url, "delete_url": delete_url})


def _create(request, form_class, title, redirect_name):
    form = form_class(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except (ValidationError, IntegrityError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else "This record conflicts with an existing fee record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Finance administration", "cancel_url": redirect_name})


def _edit(request, pk, model, form_class, title, redirect_name):
    instance = get_object_or_404(model, pk=pk)
    form = form_class(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except (ValidationError, IntegrityError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else "This record conflicts with an existing fee record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Finance administration", "cancel_url": redirect_name})


def _delete(request, pk, model, object_type, redirect_name):
    instance = get_object_or_404(model, pk=pk)
    if request.method == "POST":
        try:
            with transaction.atomic():
                instance.delete()
        except ProtectedError:
            messages.error(request, f"This {object_type} is linked to payments or fee records and cannot be deleted.")
            return redirect(redirect_name)
        messages.success(request, f"The {object_type} was deleted.")
        return redirect(redirect_name)
    return render(request, "school/confirm_delete.html", {"object": instance, "object_type": object_type, "cancel_url": redirect_name})
