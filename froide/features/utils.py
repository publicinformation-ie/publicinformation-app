from django.conf import settings

FEATURE_VIEW_PREFIXES = {
    "proof": ("froide.proof.",),
    "comments": ("django_comments.",),
    "searchalert": ("froide.searchalert.",),
    "team": ("froide.team.",),
    "organization": ("froide.organization.",),
    "oauth_apps": ("oauth2_provider.views.application.",),
    "foisite": (),
}


def disabled_features():
    return frozenset(getattr(settings, "DISABLED_FEATURES", ()))


def feature_enabled(name: str) -> bool:
    return name not in disabled_features()
