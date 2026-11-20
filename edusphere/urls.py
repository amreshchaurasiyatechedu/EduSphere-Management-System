from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy
from django.conf.urls.static import static
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path

from school.auth_views import (
    AuditedPasswordChangeView,
    AuditedPasswordResetConfirmView,
    EduSphereLoginView,
)
from school.forms import StyledPasswordChangeForm, StyledPasswordResetForm, StyledSetPasswordForm
from school.views import profile

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path(
        "login/",
        EduSphereLoginView.as_view(),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password/reset/", auth_views.PasswordResetView.as_view(
        template_name="registration/password_reset_form.html",
        email_template_name="registration/password_reset_email.txt",
        subject_template_name="registration/password_reset_subject.txt",
        form_class=StyledPasswordResetForm,
        success_url=reverse_lazy("password_reset_done"),
    ), name="password_reset"),
    path("password/reset/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="registration/password_reset_done.html",
    ), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", AuditedPasswordResetConfirmView.as_view(
        form_class=StyledSetPasswordForm,
    ), name="password_reset_confirm"),
    path("password/reset/complete/", auth_views.PasswordResetCompleteView.as_view(
        template_name="registration/password_reset_complete.html",
    ), name="password_reset_complete"),
    path("account/password/change/", AuditedPasswordChangeView.as_view(
        form_class=StyledPasswordChangeForm,
    ), name="password_change"),
    path("account/password/changed/", auth_views.PasswordChangeDoneView.as_view(
        template_name="registration/password_change_done.html",
    ), name="password_change_done"),
    path("academics/", include("apps.academics.urls")),
    path("finance-admin/", include("apps.finance.urls")),
    path("communication/", include("apps.communication.urls")),
    path("operations/", include("apps.operations.urls")),
    path("", include("school.urls")),
    path("account/profile/", profile, name="profile"),
]

if settings.DEBUG:
    urlpatterns += staticfiles_urlpatterns()
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
