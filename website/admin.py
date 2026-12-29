from django.contrib import admin

from website.models import (
    ActivityLog,
    Card,
    Farm,
    FarmMembership,
    FinancialTransaction,
    OrchardAlert,
    Parcel,
    Product,
    ProductStatus,
    Project,
    Tools,
    ToolsStatus,
    Worker,
)


@admin.register(Farm)
class FarmAdmin(admin.ModelAdmin):
    list_display = ("name", "region", "area_hectares", "currency", "subscription_plan", "created_date")
    list_filter = ("subscription_plan", "currency")
    search_fields = ("name", "region", "slug")


@admin.register(FarmMembership)
class FarmMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "farm", "role", "is_active", "joined_at")
    list_filter = ("role", "is_active")
    search_fields = ("user__username", "farm__name")


@admin.register(Parcel)
class ParcelAdmin(admin.ModelAdmin):
    list_display = ("name", "farm", "crop_type", "area_hectares", "tree_count", "irrigation_type")
    list_filter = ("irrigation_type", "farm")
    search_fields = ("name", "crop_type")


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    date_hierarchy = "created_date"
    empty_value_display = "-"
    list_display = ("name", "farm", "skill", "phone", "salary", "status", "last_employed")
    list_filter = ("status", "farm")
    search_fields = ("name", "skill", "phone")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    date_hierarchy = "created_date"
    empty_value_display = "-"
    list_display = ("name", "farm", "category", "completion", "budget", "work_hours")
    list_filter = ("category", "farm")
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    date_hierarchy = "created_date"
    empty_value_display = "-"
    list_display = ("name", "farm", "completion", "budget", "status", "expected_yield_kg")
    list_filter = ("status", "farm")
    search_fields = ("name", "status__name")


admin.site.register(ProductStatus)


@admin.register(Tools)
class ToolsAdmin(admin.ModelAdmin):
    date_hierarchy = "created_date"
    empty_value_display = "-"
    list_display = ("name", "farm", "number", "status")
    list_filter = ("status", "farm")
    search_fields = ("name", "status__name")


admin.site.register(ToolsStatus)


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    date_hierarchy = "created_date"
    empty_value_display = "-"
    list_display = ("name", "farm", "bank_name", "card_number", "budget", "is_primary")
    list_filter = ("is_primary", "farm")
    search_fields = ("name", "bank_name", "card_last4")


@admin.register(FinancialTransaction)
class FinancialTransactionAdmin(admin.ModelAdmin):
    date_hierarchy = "occurred_at"
    list_display = ("title", "farm", "tx_type", "category", "amount", "occurred_at")
    list_filter = ("tx_type", "category", "farm")
    search_fields = ("title", "notes")


@admin.register(OrchardAlert)
class OrchardAlertAdmin(admin.ModelAdmin):
    list_display = ("title", "farm", "severity", "category", "is_read", "created_date")
    list_filter = ("severity", "is_read", "farm")
    search_fields = ("title", "message")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("summary", "farm", "actor", "category", "created_date")
    list_filter = ("category", "farm")
    search_fields = ("summary",)
