from django.conf import settings
from django.contrib.auth.views import LoginView, PasswordResetView
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters

from .auth_rate_limits import check_auth_rate_limit, clear_auth_identity_rate_limit


class RateLimitedLoginView(LoginView):
    @method_decorator(sensitive_post_parameters("password"))
    def post(self, request, *args, **kwargs):
        limited, retry_after = check_auth_rate_limit(
            request=request,
            action="login",
            identity=request.POST.get("username", ""),
            identity_limit=getattr(settings, "AUTH_LOGIN_RATE_LIMIT_EMAIL", 5),
            ip_limit=getattr(settings, "AUTH_LOGIN_RATE_LIMIT_IP", 20),
        )
        if limited:
            return _too_many_requests(
                "Too many login attempts. Please wait 15 minutes and try again.",
                retry_after,
            )

        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        clear_auth_identity_rate_limit("login", user.get_username())
        return super().form_valid(form)


class RateLimitedPasswordResetView(PasswordResetView):
    @method_decorator(sensitive_post_parameters())
    def post(self, request, *args, **kwargs):
        limited, retry_after = check_auth_rate_limit(
            request=request,
            action="password-reset",
            identity=request.POST.get("email", ""),
            identity_limit=getattr(settings, "AUTH_PASSWORD_RESET_RATE_LIMIT_EMAIL", 3),
            ip_limit=getattr(settings, "AUTH_PASSWORD_RESET_RATE_LIMIT_IP", 10),
        )
        if limited:
            return _too_many_requests(
                "Too many password reset attempts. Please wait 15 minutes and try again.",
                retry_after,
            )

        return super().post(request, *args, **kwargs)


def _too_many_requests(message, retry_after):
    response = HttpResponse(message, status=429, content_type="text/plain; charset=utf-8")
    response["Retry-After"] = str(retry_after)
    return response
