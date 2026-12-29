"""Email helpers using Django's configured email backend (i18n-ready)."""

import logging
from django.conf import settings
from django.core.mail import send_mail
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)


def send_forget_password_mail(email: str, reset_url: str) -> bool:
    """Send localized password reset link through Django's configured EMAIL_BACKEND."""
    if not email:
        return False

    subject = _("Password Reset — Classic Orchard Management")
    body = _(
        "Hello,\n\n"
        "A password reset was requested for your Classic Orchard account.\n"
        "Click the secure single-use link below to choose a new password:\n\n"
        "%(url)s\n\n"
        "If you did not request this, you can safely ignore this email.\n"
    ) % {"url": reset_url}
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
        return True
    except Exception:
        logger.exception("Failed to send password reset email.")
        return False