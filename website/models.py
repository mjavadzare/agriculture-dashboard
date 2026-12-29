from decimal import Decimal
import re

from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Farm(models.Model):
    """Commercial tenant workspace representing an orchard or agricultural estate."""

    class Currency(models.TextChoices):
        IRT = "IRT", _("Toman")
        IRR = "IRR", _("Rial")
        USD = "USD", _("USD")
        EUR = "EUR", _("EUR")

    class Plan(models.TextChoices):
        FREE = "free", _("Free")
        PRO = "pro", _("Pro")
        ENTERPRISE = "enterprise", _("Enterprise")

    name = models.CharField(max_length=120, verbose_name=_("Orchard / Farm Name"))
    slug = models.SlugField(max_length=140, unique=True, allow_unicode=True)
    region = models.CharField(max_length=140, default="Bojnourd · North Khorasan", verbose_name=_("Region"))
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, default=Decimal("37.474806"), verbose_name=_("Latitude")
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, default=Decimal("57.315210"), verbose_name=_("Longitude")
    )
    area_hectares = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("2.50"),
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name=_("Total Area (ha)"),
    )
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.IRT, verbose_name=_("Currency"))
    subscription_plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.FREE, verbose_name=_("Subscription Plan"))
    monthly_budget_target = models.DecimalField(
        max_digits=15,
        decimal_places=0,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Monthly Budget Cap"),
    )
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("Farm / Orchard")
        verbose_name_plural = _("Farms & Orchards")

    def __str__(self):
        return self.name

    @property
    def currency_label(self) -> str:
        return str(self.get_currency_display())


class FarmMembership(models.Model):
    """Role-based access control binding a User to a Farm tenant."""

    class Role(models.TextChoices):
        OWNER = "owner", _("Owner")
        MANAGER = "manager", _("Operations Manager")
        AGRONOMIST = "agronomist", _("Agronomist")
        ACCOUNTANT = "accountant", _("Accountant")
        WORKER = "worker", _("Field Worker")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="farm_memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.OWNER)
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("farm", "user"), name="unique_farm_user_membership"),
        ]
        ordering = ("joined_at",)
        verbose_name = _("Farm Membership")
        verbose_name_plural = _("Farm Memberships")

    def __str__(self):
        return f"{self.user.username} @ {self.farm.name} ({self.role})"

    @property
    def can_manage_farm(self) -> bool:
        return self.role in {self.Role.OWNER, self.Role.MANAGER}

    @property
    def can_manage_finance(self) -> bool:
        return self.role in {self.Role.OWNER, self.Role.MANAGER, self.Role.ACCOUNTANT}

    @property
    def can_manage_operations(self) -> bool:
        return self.role in {self.Role.OWNER, self.Role.MANAGER, self.Role.AGRONOMIST}


class Parcel(models.Model):
    """An individual orchard block / land parcel inside a Farm."""

    class IrrigationType(models.TextChoices):
        DRIP = "drip", _("Drip Irrigation")
        FLOOD = "flood", _("Surface / Furrow")
        SPRINKLER = "sprinkler", _("Sprinkler")
        RAINFED = "rainfed", _("Rainfed")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="parcels")
    name = models.CharField(max_length=120, verbose_name=_("Parcel / Block Name"))
    crop_type = models.CharField(max_length=100, verbose_name=_("Primary Crop"))
    area_hectares = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.50"),
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name=_("Area (ha)"),
    )
    tree_count = models.PositiveIntegerField(default=0, verbose_name=_("Tree Count"))
    irrigation_type = models.CharField(
        max_length=20, choices=IrrigationType.choices, default=IrrigationType.DRIP, verbose_name=_("Irrigation Method")
    )
    soil_type = models.CharField(max_length=80, blank=True, default="", verbose_name=_("Soil Texture"))
    notes = models.TextField(blank=True, default="", verbose_name=_("Notes"))
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("Land Parcel")
        verbose_name_plural = _("Land Parcels")

    def __str__(self):
        return f"{self.name} ({self.crop_type})"


class Worker(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="workers", null=True, blank=True)
    name = models.CharField(max_length=90, verbose_name=_("Worker Name"))
    image = models.ImageField(upload_to="worker/", default="worker/default.png")
    skill = models.CharField(max_length=100, default="General Worker", verbose_name=_("Skill / Role"))
    salary = models.DecimalField(
        max_digits=14,
        decimal_places=0,
        default=Decimal("600000"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Daily Wage"),
    )
    phone = models.CharField(max_length=24, blank=True, default="", verbose_name=_("Phone Number"))
    status = models.BooleanField(default=True, verbose_name=_("Available"))
    last_employed = models.DateField(default=timezone.localdate, verbose_name=_("Last Collaboration"))
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_date",)
        verbose_name = _("Worker")
        verbose_name_plural = _("Workers")

    def __str__(self):
        return f"{self.name} - {self.id}"


class Project(models.Model):
    class Category(models.TextChoices):
        IRRIGATION = "irrigation", _("Irrigation")
        SPRAYING = "spraying", _("Spraying")
        PRUNING = "pruning", _("Pruning")
        HARVEST = "harvest", _("Harvest")
        FERTILIZING = "fertilizing", _("Fertilizing")
        MAINTENANCE = "maintenance", _("Maintenance")
        OTHER = "other", _("Other Operations")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="projects", null=True, blank=True)
    parcel = models.ForeignKey(Parcel, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects")
    name = models.CharField(max_length=120, verbose_name=_("Operation / Project Title"))
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER, verbose_name=_("Category"))
    members = models.ManyToManyField(Worker, blank=True, related_name="projects")
    budget = models.DecimalField(
        max_digits=14,
        decimal_places=0,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Allocated Budget"),
    )
    work_hours = models.DecimalField(
        max_digits=7,
        decimal_places=1,
        default=Decimal("0.0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Work Hours"),
    )
    completion = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name=_("Completion (%)"),
    )
    due_date = models.DateField(null=True, blank=True, verbose_name=_("Target Date"))
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_date",)
        verbose_name = _("Project")
        verbose_name_plural = _("Projects")

    def __str__(self):
        return f"{self.name} - {self.id}"


class ProductStatus(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = _("Product Status")
        verbose_name_plural = _("Product Statuses")

    def __str__(self):
        return self.name


class Product(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="products", null=True, blank=True)
    parcel = models.ForeignKey(Parcel, on_delete=models.SET_NULL, null=True, blank=True, related_name="products")
    name = models.CharField(max_length=100, verbose_name=_("Product Name"))
    image = models.ImageField(upload_to="product/", default="product/default.png")
    completion = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name=_("Season Progress (%)"),
    )
    status = models.ForeignKey(ProductStatus, on_delete=models.PROTECT)
    budget = models.DecimalField(
        max_digits=14,
        decimal_places=0,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Allocated Budget"),
    )
    expected_yield_kg = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        default=Decimal("0.0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Estimated Yield (kg)"),
    )
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("Product")
        verbose_name_plural = _("Products")

    def __str__(self):
        return f"{self.name} - {self.id}"


class ToolsStatus(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = _("Equipment Status")
        verbose_name_plural = _("Equipment Statuses")

    def __str__(self):
        return self.name


class Tools(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="tools", null=True, blank=True)
    name = models.CharField(max_length=100, verbose_name=_("Tool / Equipment Name"))
    image = models.ImageField(upload_to="tools/", default="tools/machine.png")
    number = models.PositiveIntegerField(default=1, verbose_name=_("Quantity"))
    status = models.ForeignKey(ToolsStatus, on_delete=models.PROTECT)
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        verbose_name = _("Equipment")
        verbose_name_plural = _("Equipment & Tools")

    def __str__(self):
        return f"{self.name} - {self.id}"


class Card(models.Model):
    """PCI-safe bank account / card record storing masked digits and exact Decimal balance."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="cards", null=True, blank=True)
    name = models.CharField(max_length=80, verbose_name=_("Account / Holder Title"))
    bank_name = models.CharField(max_length=60, blank=True, default="", verbose_name=_("Bank Name"))
    card_number = models.CharField(max_length=24, verbose_name=_("Masked Card Number"))
    card_last4 = models.CharField(max_length=4, blank=True, default="")
    image = models.ImageField(upload_to="card/", default="card/mastercard.png")
    budget = models.DecimalField(
        max_digits=16,
        decimal_places=0,
        default=Decimal("0"),
        verbose_name=_("Account Balance"),
    )
    is_primary = models.BooleanField(default=False, verbose_name=_("Primary Account"))
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-is_primary", "name")
        verbose_name = _("Bank Card")
        verbose_name_plural = _("Bank Cards")

    def __str__(self):
        return f"{self.name} (•••• {self.card_last4 or '----'})"

    def save(self, *args, **kwargs):
        digits = re.sub(r"\D", "", self.card_number or "")
        if len(digits) >= 4:
            self.card_last4 = digits[-4:]
            self.card_number = f"•••• •••• •••• {self.card_last4}"
        super().save(*args, **kwargs)


class FinancialTransaction(models.Model):
    """Immutable-style commercial financial ledger entry linked to a Farm."""

    class TxType(models.TextChoices):
        INCOME = "income", _("Income / Deposit")
        EXPENSE = "expense", _("Expense / Withdrawal")

    class Category(models.TextChoices):
        SALE = "sale", _("Harvest Sale")
        WAGES = "wages", _("Labor Wages")
        PESTICIDE = "pesticide", _("Pesticides & Crop Protection")
        FERTILIZER = "fertilizer", _("Fertilizer & Nutrition")
        IRRIGATION = "irrigation", _("Water & Irrigation")
        EQUIPMENT = "equipment", _("Equipment & Repairs")
        INSURANCE = "insurance", _("Insurance & Admin")
        OTHER = "other", _("Other")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="transactions")
    card = models.ForeignKey(Card, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions")
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions")
    tx_type = models.CharField(max_length=10, choices=TxType.choices, verbose_name=_("Transaction Type"))
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER, verbose_name=_("Category"))
    title = models.CharField(max_length=140, verbose_name=_("Description"))
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=0,
        validators=[MinValueValidator(Decimal("1"))],
        verbose_name=_("Amount"),
    )
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True, verbose_name=_("Date & Time"))
    notes = models.TextField(blank=True, default="", verbose_name=_("Notes"))
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="recorded_transactions")
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-occurred_at", "-id")
        indexes = [
            models.Index(fields=("farm", "tx_type", "occurred_at")),
        ]
        verbose_name = _("Financial Transaction")
        verbose_name_plural = _("Financial Transactions")

    def __str__(self):
        sign = "+" if self.tx_type == self.TxType.INCOME else "-"
        return f"{self.title} ({sign}{self.amount})"


class OrchardAlert(models.Model):
    """Real farm-scoped operational, climate, maintenance, and financial alerts."""

    class Severity(models.TextChoices):
        INFO = "info", _("Info")
        SUCCESS = "success", _("Success")
        WARNING = "warning", _("Warning")
        DANGER = "danger", _("High Priority")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="alerts")
    title = models.CharField(max_length=160, verbose_name=_("Alert Title"))
    message = models.TextField(verbose_name=_("Details"))
    severity = models.CharField(max_length=12, choices=Severity.choices, default=Severity.INFO)
    category = models.CharField(max_length=40, default="Operations")
    is_read = models.BooleanField(default=False, db_index=True)
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("is_read", "-created_date")
        verbose_name = _("Orchard Alert")
        verbose_name_plural = _("Orchard Alerts")

    def __str__(self):
        return f"{self.title} ({self.farm.name})"


class ActivityLog(models.Model):
    """Audit trail powering the live Dashboard Activity Chronicle."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="activity_logs")
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="farm_activities")
    category = models.CharField(max_length=30, default="general")
    summary = models.CharField(max_length=240)
    created_date = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_date", "-id")
        verbose_name = _("Orchard Event")
        verbose_name_plural = _("Activity Chronicle")

    def __str__(self):
        return self.summary