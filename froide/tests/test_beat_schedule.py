from froide.settings import Base, Production


def test_production_beat_schedule_has_no_imap_fetch():
    # Inbound FOI mail arrives by webhook; IMAP polling has no server to talk to.
    assert "fetch-mail" in Base.CELERY_BEAT_SCHEDULE
    assert "fetch-mail" not in Production.CELERY_BEAT_SCHEDULE


def test_production_beat_schedule_keeps_other_entries():
    expected = (set(Base.CELERY_BEAT_SCHEDULE) - {"fetch-mail", "check_mail_log"}) | {
        "sync-search-gateway"
    }
    assert set(Production.CELERY_BEAT_SCHEDULE) == expected


def test_production_beat_schedule_has_no_mail_log_parser():
    # Prod has no Postfix, so there is no mail.log for check_mail_log to parse.
    assert "check_mail_log" in Base.CELERY_BEAT_SCHEDULE
    assert "check_mail_log" not in Production.CELERY_BEAT_SCHEDULE
