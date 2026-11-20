from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from school.decorators import roles_required
from school.models import User
from school.view_helpers import page_for_request

from .forms import EventForm, NoticeForm
from .models import Event, Notice


@roles_required(User.Role.SCHOOL_ADMIN)
def communication_index(request):
    return redirect("communication:notice_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def notice_list(request):
    objects = Notice.objects.select_related("section", "created_by").all()
    query = request.GET.get("q", "").strip()
    if query:
        objects = objects.filter(title__icontains=query)
    page_obj = page_for_request(request, objects)
    rows = [{"pk": obj.pk, "values": [obj.title, obj.get_target_role_display() or ("Section " + str(obj.section) if obj.section else "Everyone"), obj.publish_at.strftime("%d %b %Y"), "Published" if obj.is_published else "Draft"]} for obj in page_obj]
    return _list(request, page_obj, rows, "Notices", query, "communication:notice_create", "communication:notice_edit", "communication:notice_delete", ["Title", "Audience", "Publish date", "Status"])


@roles_required(User.Role.SCHOOL_ADMIN)
def notice_create(request):
    return _create(request, NoticeForm, "Add notice", "communication:notice_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def notice_edit(request, pk):
    return _edit(request, pk, Notice, NoticeForm, "Edit notice", "communication:notice_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def notice_delete(request, pk):
    return _delete(request, pk, Notice, "notice", "communication:notice_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def event_list(request):
    objects = Event.objects.all()
    query = request.GET.get("q", "").strip()
    if query:
        objects = objects.filter(title__icontains=query)
    page_obj = page_for_request(request, objects)
    rows = [{"pk": obj.pk, "values": [obj.title, obj.starts_at.strftime("%d %b %Y %H:%M"), obj.location or "Not set", "Published" if obj.is_published else "Draft"]} for obj in page_obj]
    return _list(request, page_obj, rows, "Events", query, "communication:event_create", "communication:event_edit", "communication:event_delete", ["Event", "Start", "Location", "Status"])


@roles_required(User.Role.SCHOOL_ADMIN)
def event_create(request):
    return _create(request, EventForm, "Add event", "communication:event_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def event_edit(request, pk):
    return _edit(request, pk, Event, EventForm, "Edit event", "communication:event_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def event_delete(request, pk):
    return _delete(request, pk, Event, "event", "communication:event_list")


def _list(request, page_obj, rows, title, query, add_url, edit_url, delete_url, columns):
    return render(request, "apps/resource_list.html", {"title": title, "query": query, "columns": columns, "rows": rows, "page_obj": page_obj, "add_url": add_url, "edit_url": edit_url, "delete_url": delete_url})


def _create(request, form_class, title, redirect_name):
    form = form_class(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                instance = form.save(commit=False)
                instance.created_by = request.user
                instance.full_clean()
                instance.save()
        except (ValidationError, IntegrityError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else "This record conflicts with an existing communication record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Communication administration", "cancel_url": redirect_name})


def _edit(request, pk, model, form_class, title, redirect_name):
    instance = get_object_or_404(model, pk=pk)
    form = form_class(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                instance = form.save(commit=False)
                instance.full_clean()
                instance.save()
        except (ValidationError, IntegrityError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else "This record conflicts with an existing communication record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Communication administration", "cancel_url": redirect_name})


def _delete(request, pk, model, object_type, redirect_name):
    instance = get_object_or_404(model, pk=pk)
    if request.method == "POST":
        try:
            instance.delete()
        except ProtectedError:
            messages.error(request, f"This {object_type} is linked to other records and cannot be deleted.")
            return redirect(redirect_name)
        messages.success(request, f"The {object_type} was deleted.")
        return redirect(redirect_name)
    return render(request, "school/confirm_delete.html", {"object": instance, "object_type": object_type, "cancel_url": redirect_name})
