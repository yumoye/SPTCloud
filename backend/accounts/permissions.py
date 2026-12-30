from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated


def may_run_tasks(request) -> bool:
    """Whether the user may start and stop tasks and the GPU instance, which costs money.

    The address must be verified: anyone can sign up with, or change to, the address of another
    person, but cannot confirm it.
    """
    if settings.AUTH_DISABLED:
        return True
    claims = request.auth or {}
    verified = str(claims.get("email_verified", "")).lower() == "true"
    return verified and claims.get("email", "").strip().lower() in settings.TASK_RUNNER_EMAILS


class MayRunTasks(IsAuthenticated):
    """Everyone who is signed in may read. Every other request needs an address on the list."""

    message = "Your account can look at everything, but it may not run tasks."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method in SAFE_METHODS or may_run_tasks(request)
