from django.apps import AppConfig


class OutboundBreakerConfig(AppConfig):
    name = "froide.outbound_breaker"
    label = "outbound_breaker"
    default_auto_field = "django.db.models.AutoField"
