from django.http import Http404
from django.utils.deprecation import MiddlewareMixin

from .utils import FEATURE_VIEW_PREFIXES, SUBCLASS_FEATURES, disabled_features


class DisabledFeatureMiddleware(MiddlewareMixin):
    """404 views of disabled features before any view decorator (e.g. login) runs."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        disabled = disabled_features()
        if not disabled:
            return None
        # Class instances used as views (e.g. feeds) have no __name__
        view_name = getattr(view_func, "__name__", type(view_func).__name__)
        name = f"{view_func.__module__}.{view_name}"
        view_class = getattr(view_func, "view_class", None)
        class_names = [
            f"{cls.__module__}.{cls.__name__}"
            for cls in getattr(view_class, "__mro__", ())
        ]
        for feature in disabled:
            prefixes = FEATURE_VIEW_PREFIXES.get(feature, ())
            names = [name]
            if feature in SUBCLASS_FEATURES:
                names += class_names
            if any(n.startswith(prefixes) for n in names):
                raise Http404()
        return None
