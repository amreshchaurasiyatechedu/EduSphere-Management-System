from django.contrib.auth.views import LoginView, PasswordChangeView, PasswordResetConfirmView
from django.urls import reverse, reverse_lazy

from apps.operations.services import record_activity

from .authentication import EmailOrUsernameAuthenticationForm


class EduSphereLoginView(LoginView):
    template_name = "registration/login.html"
    authentication_form = EmailOrUsernameAuthenticationForm

    def get_success_url(self):
        if self.request.user.must_change_password:
            return reverse("password_change")
        return super().get_success_url()

    def form_valid(self, form):
        response = super().form_valid(form)
        record_activity(
            actor=self.request.user,
            action="auth.login_succeeded",
            instance=self.request.user,
        )
        return response


class AuditedPasswordChangeView(PasswordChangeView):
    template_name = "registration/password_change_form.html"
    success_url = reverse_lazy("password_change_done")

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.user.must_change_password = False
        self.request.user.save(update_fields=["must_change_password", "updated_at"])
        record_activity(
            actor=self.request.user,
            action="auth.password_changed",
            instance=self.request.user,
        )
        return response


class AuditedPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "registration/password_reset_confirm.html"
    success_url = reverse_lazy("password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.user
        user.must_change_password = False
        user.save(update_fields=["must_change_password", "updated_at"])
        record_activity(
            actor=user,
            action="auth.password_reset_completed",
            instance=user,
        )
        return response
