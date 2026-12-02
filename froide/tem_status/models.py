from django.db import models
from django.utils import timezone


class TemDeliveryStatus(models.Model):
    """Provider-side delivery state for one outbound FOI message.

    Fork-only, so the core ``DeliveryStatus`` model and the requester-visible
    status stay untouched. ``DeliveryStatus`` remains the single source of truth
    for the UI; this row holds the provider id used for polling and the raw
    provider state for diagnostics.
    """

    message = models.OneToOneField(
        "foirequest.FoiMessage",
        on_delete=models.CASCADE,
        related_name="tem_delivery",
    )
    provider_message_id = models.CharField(max_length=64, unique=True, db_index=True)
    provider_status = models.CharField(max_length=32, blank=True)
    provider_flags = models.JSONField(default=list, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "TEM delivery status"
        verbose_name_plural = "TEM delivery statuses"
        ordering = ("-created",)

    def __str__(self):
        return "%s: %s" % (self.provider_message_id, self.provider_status)
