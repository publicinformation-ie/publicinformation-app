from practice_responder.guard import (
    is_allowed_reply_target,
    normalise_address,
    token_matches,
)

REPLY_DOMAIN = "in.publicinformation.ie"


def test_normalise_strips_display_name_and_lowercases():
    assert normalise_address("Some User <ABC@In.Example.IE>") == "abc@in.example.ie"


def test_normalise_handles_a_bare_address():
    assert normalise_address("abc@example.ie") == "abc@example.ie"


def test_normalise_handles_empty_input():
    assert normalise_address("") == ""
    assert normalise_address(None) == ""


def test_token_matches_correct_token():
    assert token_matches("s3cret", "s3cret") is True


def test_token_rejects_wrong_token():
    assert token_matches("s3cret", "wrong") is False


def test_token_rejects_missing_token():
    assert token_matches("s3cret", None) is False
    assert token_matches("s3cret", "") is False


def test_token_rejects_everything_when_no_token_is_configured():
    # An unset token must fail closed, never open.
    assert token_matches("", "") is False
    assert token_matches("", "anything") is False


def test_reply_target_allows_the_request_secret_address():
    assert (
        is_allowed_reply_target("abc123def@in.publicinformation.ie", REPLY_DOMAIN)
        is True
    )


def test_reply_target_rejects_a_third_party_address():
    # THE load-bearing guard: without it a leaked token makes this
    # container a backscatter source aimed at arbitrary recipients.
    assert is_allowed_reply_target("victim@gmail.com", REPLY_DOMAIN) is False


def test_reply_target_rejects_a_lookalike_suffix():
    assert (
        is_allowed_reply_target(
            "attacker@evil-in.publicinformation.ie.example.com", REPLY_DOMAIN
        )
        is False
    )
    assert (
        is_allowed_reply_target("attacker@notin.publicinformation.ie", REPLY_DOMAIN)
        is False
    )


def test_reply_target_rejects_the_bare_domain_with_no_local_part():
    assert is_allowed_reply_target("@in.publicinformation.ie", REPLY_DOMAIN) is False


def test_reply_target_rejects_multiple_at_signs():
    assert (
        is_allowed_reply_target(
            "a@evil.example.com@in.publicinformation.ie", REPLY_DOMAIN
        )
        is False
    )


def test_reply_target_is_case_insensitive():
    assert is_allowed_reply_target("ABC@IN.PublicInformation.IE", REPLY_DOMAIN) is True
