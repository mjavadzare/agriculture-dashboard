from django.contrib import admin
from account.models import APIToken, Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "created_date", "token_expires_at", "token_used_at")
    readonly_fields = ("forget_password_token", "created_date")


@admin.register(APIToken)
class APITokenAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "key_prefix", "is_active", "last_used_at", "created_at")
    list_filter = ("is_active",)
    readonly_fields = ("key_prefix", "key_hash", "last_used_at", "created_at")
