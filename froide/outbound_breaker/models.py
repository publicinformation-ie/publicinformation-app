from django.db import models
from django.utils import timezone


class BreakerState(models.Model):
    """Singleton row. Latching: only a human (admin action) clears it."""

    tripped = models.BooleanField(default=False)
    tripped_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "outbound circuit breaker"
        verbose_name_plural = "outbound circuit breaker"

    def __str__(self):
        return "TRIPPED: %s" % self.reason if self.tripped else "closed"

    @classmethod
    def get(cls, for_update=False):
        qs = cls.objects.select_for_update() if for_update else cls.objects
        obj = qs.filter(pk=1).first()
        if obj is None:
            obj, _created = cls.objects.get_or_create(pk=1)
            if for_update:
                obj = cls.objects.select_for_update().get(pk=1)
        return obj

    def trip(self, reason):
        self.tripped = True
        self.tripped_at = timezone.now()
        self.reason = reason[:255]
        self.save()


class SendEvent(models.Model):
    created = models.DateTimeField(default=timezone.now, db_index=True)


class HeldMessage(models.Model):
    message = models.OneToOneField(
        "foirequest.FoiMessage", on_delete=models.CASCADE, related_name="held"
    )
    held_at = models.DateTimeField(default=timezone.now)
    # [[name, base64 bytes, mimetype], ...] for send-time attachments (proof)
    attachments_json = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["held_at", "id"]
