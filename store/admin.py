from django.contrib import admin
from django.utils import timezone

from .models import (
    AnalysisResult,
    APIToken,
    Application,
    Developer,
    GPGKey,
    ModerationDecision,
    Submission,
)


@admin.register(Developer)
class DeveloperAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active", "created_at"]
    list_filter = ["is_active"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(APIToken)
class APITokenAdmin(admin.ModelAdmin):
    list_display = ["developer", "name", "prefix", "created_at", "last_used_at", "revoked_at"]
    readonly_fields = [
        "developer",
        "name",
        "prefix",
        "token_hash",
        "created_at",
        "last_used_at",
        "revoked_at",
    ]
    actions = ["revoke_tokens"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Révoquer les jetons sélectionnés")
    def revoke_tokens(self, request, queryset):
        queryset.filter(revoked_at__isnull=True).update(revoked_at=timezone.now())


@admin.register(GPGKey)
class GPGKeyAdmin(admin.ModelAdmin):
    list_display = ["developer", "fingerprint", "is_verified", "created_at", "revoked_at"]
    list_filter = ["is_verified", "revoked_at"]
    readonly_fields = [
        "developer",
        "public_key",
        "fingerprint",
        "challenge",
        "is_verified",
        "created_at",
        "verified_at",
        "revoked_at",
    ]
    actions = ["revoke_keys"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Révoquer les clés sélectionnées")
    def revoke_keys(self, request, queryset):
        queryset.filter(revoked_at__isnull=True).update(revoked_at=timezone.now())


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ["name", "package_name", "developer", "is_active", "updated_at"]
    list_filter = ["is_active", "developer"]
    search_fields = ["name", "package_name", "summary"]
    readonly_fields = ["slug", "created_at", "updated_at"]


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = [
        "application",
        "evr",
        "architecture",
        "developer",
        "status",
        "created_at",
        "published_at",
    ]
    list_filter = ["status", "architecture", "developer"]
    search_fields = ["application__name", "application__package_name", "sha256"]
    readonly_fields = [
        "id",
        "application",
        "developer",
        "gpg_key",
        "epoch",
        "version",
        "release",
        "architecture",
        "changelog",
        "rpm_file",
        "original_filename",
        "file_size",
        "sha256",
        "status",
        "moderation_reason",
        "moderated_by",
        "moderated_at",
        "published_at",
        "publication_receipt",
        "created_at",
        "updated_at",
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AnalysisResult)
class AnalysisResultAdmin(admin.ModelAdmin):
    list_display = ["submission", "name", "status", "created_at"]
    list_filter = ["status", "name"]
    readonly_fields = ["submission", "name", "status", "detail", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ModerationDecision)
class ModerationDecisionAdmin(admin.ModelAdmin):
    list_display = ["submission", "moderator", "decision", "created_at"]
    list_filter = ["decision", "moderator"]
    readonly_fields = ["submission", "moderator", "decision", "reason", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
