from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from .models import BreakerState, HeldMessage
from .tasks import discard_and_ban, release_held_messages


@admin.register(BreakerState)
class BreakerStateAdmin(admin.ModelAdmin):
    list_display = ("__str__", "tripped", "tripped_at", "held_count")
    actions = ["release_all", "discard_all_and_ban"]

    def has_release_permission(self, request):
        return request.user.is_superuser

    def has_discard_permission(self, request):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Held messages")
    def held_count(self, obj):
        return HeldMessage.objects.count()

    def _confirm(self, request, queryset, action, title):
        if request.POST.get("confirm") == "yes":
            return True
        ctx = {
            **self.admin_site.each_context(request),
            "title": title,
            "action": action,
            "held_count": HeldMessage.objects.count(),
            "queryset": queryset,
            "opts": self.model._meta,
            "action_checkbox_name": admin.helpers.ACTION_CHECKBOX_NAME,
        }
        return render(request, "admin/outbound_breaker/confirm.html", ctx)

    @admin.action(description="Release all held mail (paced)", permissions=["release"])
    def release_all(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied
        resp = self._confirm(request, queryset, "release_all", "Release all held mail")
        if resp is not True:
            return resp
        release_held_messages.delay()
        self.message_user(request, "Release started.", messages.SUCCESS)

    @admin.action(
        description="Discard all held mail and ban originating accounts",
        permissions=["discard"],
    )
    def discard_all_and_ban(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied
        resp = self._confirm(
            request, queryset, "discard_all_and_ban", "Discard all and ban"
        )
        if resp is not True:
            return resp
        discard_and_ban.delay()
        self.message_user(request, "Discard and ban done.", messages.SUCCESS)
