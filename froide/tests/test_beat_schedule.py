from froide.settings import Base, Production


def test_production_beat_schedule_has_no_imap_fetch():
    # Inbound FOI mail arrives by webhook; IMAP polling has no server to talk to.
    assert "fetch-mail" in Base.CELERY_BEAT_SCHEDULE
    assert "fetch-mail" not in Production.CELERY_BEAT_SCHEDULE


def test_production_beat_schedule_keeps_other_entries():
    expected = set(Base.CELERY_BEAT_SCHEDULE) - {"fetch-mail"}
    assert set(Production.CELERY_BEAT_SCHEDULE) == expected
