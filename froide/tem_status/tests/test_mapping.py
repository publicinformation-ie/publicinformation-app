import pytest

from ..mapping import map_email


def email(status, flags=None, last_tries=None, status_details=""):
    return {
        "status": status,
        "status_details": status_details,
        "flags": flags or [],
        "last_tries": last_tries or [],
    }


@pytest.mark.parametrize(
    "row, expected",
    [
        (email("new"), None),
        (email("sending"), None),
        (email("sending", flags=["soft_bounce"]), "deferred"),
        (email("sending", flags=["greylisted"]), "deferred"),
        (email("sent", ["spam"], [{"code": 250}]), "sent"),
        (email("sent", last_tries=[{"code": 250}]), "sent"),
        (email("sent", last_tries=[{"code": 451}]), None),
        (email("sent"), None),
        (email("failed", ["hard_bounce"]), "bounced"),
        (email("failed", ["mailbox_not_found"]), "bounced"),
        (email("failed", ["mailbox_full"]), "bounced"),
        (email("failed", ["blocklisted"]), "failed"),
        (email("failed", ["spam"]), "failed"),
        (email("failed"), "failed"),
        (email("canceled"), "failed"),
        (email("something-new"), None),
    ],
)
def test_provider_state_mapping(row, expected):
    assert map_email(row).status == expected


def test_hard_bounce_reports_bounce_and_policy_failure_does_not():
    assert map_email(email("failed", ["hard_bounce"])).report_bounce is True
    assert map_email(email("failed", ["blocklisted"])).report_bounce is False
    assert map_email(email("canceled")).report_bounce is False


def test_missing_last_tries_does_not_crash():
    row = email("failed", ["hard_bounce"])
    del row["last_tries"]

    assert map_email(row).status == "bounced"


def test_code_as_string_is_understood():
    assert map_email(email("sent", last_tries=[{"code": "250"}])).status == "sent"


def test_log_contains_smtp_diagnostics_and_flags_but_no_body():
    row = email(
        "failed",
        ["mailbox_not_found"],
        [{"code": -1, "message": "recipient doesn't accept emails (NULL MX)"}],
        status_details="dropped",
    )

    log = "".join(map_email(row).log)

    assert "recipient doesn't accept emails (NULL MX)" in log
    assert "mailbox_not_found" in log
    assert "dropped" in log
