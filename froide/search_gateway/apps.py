from django.apps import AppConfig


class SearchGatewayConfig(AppConfig):
    name = "froide.search_gateway"
    label = "search_gateway"
    default_auto_field = "django.db.models.AutoField"

    def ready(self):
        from . import signals  # noqa: F401
