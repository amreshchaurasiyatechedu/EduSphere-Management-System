from urllib.parse import urlsplit

from django.conf import settings
from django.shortcuts import redirect


class FirstLoginPasswordChangeMiddleware:
    allowed_url_names = {"password_change", "password_change_done", "logout"}

    def __init__(self, get_response):
        self.get_response = get_response
        self.static_prefix = "/" + urlsplit(settings.STATIC_URL).path.lstrip("/")
        self.media_prefix = "/" + urlsplit(settings.MEDIA_URL).path.lstrip("/")

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = request.user
        if (
            user.is_authenticated
            and user.must_change_password
            and getattr(request.resolver_match, "url_name", None) not in self.allowed_url_names
            and not request.path_info.startswith((self.static_prefix, self.media_prefix))
        ):
            return redirect("password_change")
        return None
