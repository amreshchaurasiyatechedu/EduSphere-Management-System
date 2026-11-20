from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render

from school.decorators import roles_required
from school.models import User
from school.view_helpers import page_for_request

from .forms import LeaveApplicationForm
from .models import LeaveApplication


@roles_required(User.Role.SCHOOL_ADMIN)
def leave_list(request):
    objects = LeaveApplication.objects.select_related("staff", "reviewed_by").all()
    query = request.GET.get("q", "").strip()
    if query:
        objects = objects.filter(staff__first_name__icontains=query) | objects.filter(staff__last_name__icontains=query)
    page_obj = page_for_request(request, objects)
    rows = [{"pk": obj.pk, "values": [str(obj.staff), f"{obj.start_date:%d %b %Y} – {obj.end_date:%d %b %Y}", obj.get_status_display(), obj.reason]} for obj in page_obj]
    return render(request, "apps/resource_list.html", {"title": "Leave applications", "query": query, "columns": ["Staff", "Dates", "Status", "Reason"], "rows": rows, "page_obj": page_obj, "add_url": "operations:leave_create", "edit_url": "operations:leave_edit", "delete_url": "operations:leave_delete"})


@roles_required(User.Role.SCHOOL_ADMIN)
def leave_create(request):
    return _leave_form(request, LeaveApplicationForm, None, "Add leave application", "operations:leave_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def leave_edit(request, pk):
    instance = get_object_or_404(LeaveApplication, pk=pk)
    return _leave_form(request, LeaveApplicationForm, instance, "Edit leave application", "operations:leave_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def leave_delete(request, pk):
    instance = get_object_or_404(LeaveApplication, pk=pk)
    if request.method == "POST":
        instance.delete()
        messages.success(request, "The leave application was deleted.")
        return redirect("operations:leave_list")
    return render(request, "school/confirm_delete.html", {"object": instance, "object_type": "leave application", "cancel_url": "operations:leave_list"})


def _leave_form(request, form_class, instance, title, redirect_name):
    form = form_class(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                leave = form.save(commit=False)
                leave.full_clean()
                leave.save()
        except (ValidationError, IntegrityError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else "This leave record conflicts with an existing record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Staff operations", "cancel_url": redirect_name})
