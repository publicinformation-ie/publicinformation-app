from .utils import disabled_features


def features(request):
    return {"disabled_features": disabled_features()}
