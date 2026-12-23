from django.http import Http404
from django.utils.deprecation import MiddlewareMixin

from .utils import FEATURE_VIEW_PREFIXES, disabled_features


class DisabledFeatureMiddleware(MiddlewareMixin):
    """404 views of disabled features before any view decorator (e.g. login) runs."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        disabled = disabled_features()
        if not disabled:
            return None
        # Class instances used as views (e.g. feeds) have no __name__
        view_name = getattr(view_func, "__name__", type(view_func).__name__)
        name = f"{view_func.__module__}.{view_name}"
        for feature in disabled:
            for prefix in FEATURE_VIEW_PREFIXES.get(feature, ()):
                if name.startswith(prefix):
                    raise Http404()
        return None
