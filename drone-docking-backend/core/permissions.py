import secrets

from django.conf import settings
from rest_framework.permissions import BasePermission, SAFE_METHODS


class DashboardReadDeviceWritePermission(BasePermission):
    def has_permission(self, request, view):
        if request.method == "OPTIONS":
            return True

        if request.method in SAFE_METHODS:
            return bool(
                request.user and request.user.is_authenticated
            )

        expected_key = getattr(
            settings,
            "DRONE_DOCKING_DEVICE_KEY",
            "",
        )

        provided_key = request.headers.get(
            "X-Device-Key",
            "",
        )

        if not expected_key or not provided_key:
            return False

        return secrets.compare_digest(
            str(provided_key),
            str(expected_key),
        )
