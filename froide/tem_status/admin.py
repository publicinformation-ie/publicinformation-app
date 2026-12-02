from django.contrib import admin

from .models import TemDeliveryStatus


@admin.register(TemDeliveryStatus)
class TemDeliveryStatusAdmin(admin.ModelAdmin):
    """Read-only diagnostic view of provider delivery state."""

    list_display = (
        "provider_message_id",
        "message",
        "provider_status",
        "last_checked_at",
        "created",
    )
    list_select_related = ("message",)
    search_fields = (
        "provider_message_id",
        "message__email_message_id",
        "message__subject",
    )
    readonly_fields = (
        "message",
        "provider_message_id",
        "provider_status",
        "provider_flags",
        "last_checked_at",
        "created",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
