"""Hardened authentication backend supporting case-insensitive username or email login."""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

UserModel = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """
    Authenticate against either username or email (case-insensitive) while
    ALWAYS enforcing password verification and constant-time dummy hashing on miss.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None

        identifier = username.strip()
        candidates = list(
            UserModel.objects.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier)
            ).order_by("id")[:5]
        )

        if not candidates:
            # Mitigate timing-based user enumeration
            UserModel().set_password(password)
            return None

        for user in candidates:
            if user.check_password(password) and self.user_can_authenticate(user):
                return user

        return None
