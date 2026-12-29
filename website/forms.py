from django import forms
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from website.models import (
    Card,
    Farm,
    FarmMembership,
    FinancialTransaction,
    OrchardAlert,
    Parcel,
    Product,
    Project,
    Tools,
    Worker,
)


def _apply_control_classes(form: forms.BaseForm):
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
            continue
        existing = widget.attrs.get("class", "")
        widget.attrs["class"] = f"{existing} form-control".strip()


class FarmForm(forms.ModelForm):
    class Meta:
        model = Farm
        fields = (
            "name",
            "region",
            "area_hectares",
            "latitude",
            "longitude",
            "currency",
            "monthly_budget_target",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_control_classes(self)


class FarmCreateForm(forms.ModelForm):
    class Meta:
        model = Farm
        fields = ("name", "region", "area_hectares", "currency")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_control_classes(self)


class FarmMemberInviteForm(forms.Form):
    identifier = forms.CharField(
        max_length=150,
        label=_("Member Username or Email"),
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "username / email"}),
    )
    role = forms.ChoiceField(
        choices=FarmMembership.Role.choices,
        initial=FarmMembership.Role.MANAGER,
        label=_("Role & Access Level"),
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    def clean_identifier(self):
        value = self.cleaned_data["identifier"].strip()
        user = User.objects.filter(Q(username__iexact=value) | Q(email__iexact=value), is_active=True).first()
        if user is None:
            raise forms.ValidationError(_("No active user found with that username or email."))
        self.resolved_user = user
        return value


class ParcelForm(forms.ModelForm):
    class Meta:
        model = Parcel
        fields = ("name", "crop_type", "area_hectares", "tree_count", "irrigation_type", "soil_type", "notes")
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_control_classes(self)


class WorkerForm(forms.ModelForm):
    class Meta:
        model = Worker
        fields = ("name", "skill", "salary", "phone", "status", "last_employed")
        widgets = {
            "last_employed": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_control_classes(self)


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ("name", "category", "parcel", "members", "budget", "work_hours", "completion", "due_date")
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "members": forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, farm=None, **kwargs):
        super().__init__(*args, **kwargs)
        if farm is not None:
            self.fields["parcel"].queryset = Parcel.objects.filter(farm=farm)
            self.fields["members"].queryset = Worker.objects.filter(farm=farm)
        self.fields["parcel"].empty_label = _("Whole Orchard (No Specific Parcel)")
        _apply_control_classes(self)


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ("name", "parcel", "status", "budget", "expected_yield_kg", "completion")

    def __init__(self, *args, farm=None, **kwargs):
        super().__init__(*args, **kwargs)
        if farm is not None:
            self.fields["parcel"].queryset = Parcel.objects.filter(farm=farm)
        self.fields["parcel"].empty_label = _("Whole Orchard")
        _apply_control_classes(self)


class ToolsForm(forms.ModelForm):
    class Meta:
        model = Tools
        fields = ("name", "number", "status")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_control_classes(self)


class CardForm(forms.ModelForm):
    class Meta:
        model = Card
        fields = ("name", "bank_name", "card_number", "budget", "is_primary")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["card_number"].widget.attrs["placeholder"] = _("e.g. 6104337845947852 (only last 4 digits stored)")
        _apply_control_classes(self)


class FinancialTransactionForm(forms.ModelForm):
    class Meta:
        model = FinancialTransaction
        fields = ("tx_type", "category", "title", "amount", "card", "project", "product", "notes")
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, farm=None, **kwargs):
        super().__init__(*args, **kwargs)
        if farm is not None:
            self.fields["card"].queryset = Card.objects.filter(farm=farm)
            self.fields["project"].queryset = Project.objects.filter(farm=farm)
            self.fields["product"].queryset = Product.objects.filter(farm=farm)
        self.fields["card"].empty_label = _("Cash / No Card")
        self.fields["project"].empty_label = _("Unlinked Operation")
        self.fields["product"].empty_label = _("Unlinked Product")
        _apply_control_classes(self)


class OrchardAlertForm(forms.ModelForm):
    class Meta:
        model = OrchardAlert
        fields = ("title", "severity", "category", "message")
        widgets = {
            "message": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_control_classes(self)


class APITokenCreateForm(forms.Form):
    name = forms.CharField(
        max_length=80,
        label=_("API Key Title"),
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": _("e.g. Orchard Mobile App")}),
    )
