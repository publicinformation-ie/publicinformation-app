from django.conf import settings

from froide.settings import Base


def test_tem_delivery_tracking_is_off_by_default():
    assert Base.TEM_DELIVERY_TRACKING_ENABLED.default is False
    assert settings.TEM_DELIVERY_TRACKING_ENABLED is False


def test_tem_delivery_beat_entry_is_registered():
    entry = settings.CELERY_BEAT_SCHEDULE["tem-delivery-status"]
    assert entry["task"] == "froide.tem_status.tasks.poll_delivery_status"
