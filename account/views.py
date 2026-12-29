import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from account.forms import ForgetPasswordForm, ResetPasswordForm, SignUpForm
from account.models import Profile
from account.sendgmail import send_forget_password_mail

logger = logging.getLogger(__name__)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("website:dashboard")

    form = AuthenticationForm(request=request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            username = form.cleaned_data.get("username")
            password = form.cleaned_data.get("password")
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                next_url = request.POST.get("next") or request.GET.get("next")
                if next_url and url_has_allowed_host_and_scheme(
                    url=next_url,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    return redirect(next_url)
                return redirect("website:dashboard")
        messages.error(request, _("Invalid username or password. Please try again."))

    return render(request, "account/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        logout(request)
        messages.info(request, _("You have been signed out successfully."))
    return redirect("account:login")


def signup_view(request):
    if request.user.is_authenticated:
        return redirect("website:dashboard")

    form = SignUpForm(data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    user.email = form.cleaned_data["email"]
                    user.save()

                    from website.services import ensure_user_has_farm

                    farm_name = (form.cleaned_data.get("farm_name") or "").strip()
                    ensure_user_has_farm(user, preferred_name=farm_name or None)
            except IntegrityError:
                messages.error(request, _("That username or email address is already registered."))
                return render(request, "account/signup.html", {"form": form})

            messages.success(request, _("Your account and orchard workspace have been created. Please sign in."))
            return redirect("account:login")
        else:
            messages.error(request, _("Please review and fix the errors in the registration form."))

    return render(request, "account/signup.html", {"form": form})


def forget_password_view(request):
    if request.user.is_authenticated:
        return redirect("website:dashboard")

    form = ForgetPasswordForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        identifier = form.cleaned_data["identifier"].strip()
        user = User.objects.filter(
            Q(username__iexact=identifier) | Q(email__iexact=identifier),
            is_active=True,
        ).first()

        if user and user.email:
            raw_token = Profile.issue_reset_token(user)
            reset_path = reverse("account:reset-password", kwargs={"token": raw_token})
            reset_url = request.build_absolute_uri(reset_path)
            send_forget_password_mail(user.email, reset_url)

        messages.success(
            request,
            _("If an active account matches that identifier, a password reset link has been emailed."),
        )
        return redirect("account:login")

    return render(request, "account/forget-password.html", {"form": form})


def reset_password_view(request, token):
    if request.user.is_authenticated:
        return redirect("website:dashboard")

    profile_obj = Profile.get_valid_reset_record(token)
    if profile_obj is None:
        messages.error(request, _("The password reset link is invalid or has expired."))
        return redirect("account:forget-password")

    target_user = profile_obj.user
    form = ResetPasswordForm(user=target_user, data=request.POST or None)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            target_user.set_password(form.cleaned_data["password1"])
            target_user.save(update_fields=["password"])
            profile_obj.mark_used()

        messages.success(request, _("Your password has been updated. Please sign in with your new password."))
        return redirect("account:login")

    return render(request, "account/reset-password.html", {"form": form, "token": token})
