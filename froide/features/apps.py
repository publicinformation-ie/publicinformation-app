import functools

from django.apps import AppConfig

from .utils import feature_enabled

MENU_FEATURE_MODULES = {
    "froide.team.apps": "team",
    "froide.organization.apps": "organization",
}


def _gate(callback, feature):
    @functools.wraps(callback)
    def wrapper(request):
        if not feature_enabled(feature):
            return None
        return callback(request)

    return wrapper


class FeaturesConfig(AppConfig):
    name = "froide.features"
    verbose_name = "Feature switches"

    def ready(self):
        from froide.account.menu import menu_registry

        menu_registry.callbacks = [
            _gate(cb, MENU_FEATURE_MODULES[cb.__module__])
            if cb.__module__ in MENU_FEATURE_MODULES
            else cb
            for cb in menu_registry.callbacks
        ]
