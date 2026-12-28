from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import AppUser


class ProjectJWTAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise AuthenticationFailed("توکن نامعتبر است.")
        try:
            claims = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
            user = AppUser.objects.get(pk=claims.get("id"), is_active=True)
        except (jwt.PyJWTError, AppUser.DoesNotExist, TypeError, ValueError):
            raise AuthenticationFailed("توکن نامعتبر یا منقضی شده است.")
        return user, claims


def issue_token(user):
    duration = settings.JWT_EXPIRES_IN.strip().lower()
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    try:
        seconds = int(duration[:-1]) * units[duration[-1]] if duration[-1] in units else int(duration)
    except (ValueError, IndexError):
        seconds = 7 * 86400
    return jwt.encode({
        "id": user.pk, "name": user.name, "email": user.email, "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=seconds),
    }, settings.JWT_SECRET, algorithm="HS256")
