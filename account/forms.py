from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.utils.translation import gettext_lazy as _

username_validator = UnicodeUsernameValidator()


class SignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, min_length=2, required=True, label=_("First Name"))
    last_name = forms.CharField(max_length=150, min_length=2, required=True, label=_("Last Name"))
    email = forms.EmailField(max_length=254, required=True, label=_("Email Address"))
    username = forms.CharField(
        label=_("Username"),
        max_length=150,
        validators=[username_validator],
    )
    farm_name = forms.CharField(
        label=_("Orchard / Farm Name"),
        max_length=120,
        required=False,
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "password1", "password2")

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("This email address is already registered."))
        return email

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_("This username is already taken."))
        return username


class ForgetPasswordForm(forms.Form):
    identifier = forms.CharField(max_length=254, required=True, label=_("Username or Email Address"))


class ResetPasswordForm(forms.Form):
    password1 = forms.CharField(widget=forms.PasswordInput, required=True, label=_("New Password"))
    password2 = forms.CharField(widget=forms.PasswordInput, required=True, label=_("Confirm New Password"))

    def __init__(self, user=None, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", _("The two password fields did not match."))
        elif p1:
            password_validation.validate_password(p1, self.user)
        return cleaned
