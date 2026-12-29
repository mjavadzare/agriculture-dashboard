import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


def hash_secret_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest so raw secrets are never persisted at rest."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class Profile(models.Model):
    """Stores single-use, expiring, hashed password-reset tokens for a user."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reset_profiles")
    forget_password_token = models.CharField(max_length=128, db_index=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    token_used_at = models.DateTimeField(null=True, blank=True)
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_date",)
        verbose_name = "توکن بازیابی رمز"
        verbose_name_plural = "توکن‌های بازیابی رمز"

    def __str__(self):
        return f"{self.user.username} ({self.created_date:%Y-%m-%d})"

    @classmethod
    def issue_reset_token(cls, user: User) -> str:
        """Invalidate prior unused reset tokens and issue a fresh high-entropy token."""
        now = timezone.now()
        cls.objects.filter(user=user, token_used_at__isnull=True).update(token_used_at=now)
        raw_token = secrets.token_urlsafe(32)
        ttl = getattr(settings, "PASSWORD_RESET_TOKEN_TTL_SECONDS", 3600)
        cls.objects.create(
            user=user,
            forget_password_token=hash_secret_token(raw_token),
            token_expires_at=now + timedelta(seconds=ttl),
        )
        return raw_token

    @classmethod
    def get_valid_reset_record(cls, raw_token: str):
        """Resolve a raw reset token only if it exists, is unused, and has not expired."""
        if not raw_token:
            return None
        digest = hash_secret_token(raw_token)
        now = timezone.now()
        return (
            cls.objects.select_related("user")
            .filter(
                forget_password_token=digest,
                token_used_at__isnull=True,
                token_expires_at__gt=now,
            )
            .first()
        )

    def mark_used(self):
        now = timezone.now()
        Profile.objects.filter(user=self.user, token_used_at__isnull=True).update(token_used_at=now)


class APIToken(models.Model):
    """Bearer API token for mobile apps, PWA sync, and commercial integrations."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_tokens")
    name = models.CharField(max_length=80, verbose_name="عنوان کلید")
    key_prefix = models.CharField(max_length=12, db_index=True)
    key_hash = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "توکن API"
        verbose_name_plural = "توکن‌های API"

    def __str__(self):
        return f"{self.name} ({self.key_prefix}...)"

    @classmethod
    def create_for_user(cls, user: User, name: str = "کلید اصلی") -> tuple["APIToken", str]:
        raw_key = f"orch_{secrets.token_urlsafe(32)}"
        token = cls.objects.create(
            user=user,
            name=name,
            key_prefix=raw_key[:12],
            key_hash=hash_secret_token(raw_key),
        )
        return token, raw_key

    @classmethod
    def authenticate_raw_key(cls, raw_key: str):
        if not raw_key:
            return None
        digest = hash_secret_token(raw_key.strip())
        token = (
            cls.objects.select_related("user")
            .filter(key_hash=digest, is_active=True, user__is_active=True)
            .first()
        )
        if token:
            cls.objects.filter(pk=token.pk).update(last_used_at=timezone.now())
        return token