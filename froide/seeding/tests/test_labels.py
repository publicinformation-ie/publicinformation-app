from datetime import timedelta

from django.template import Context, Template
from django.utils import timezone

import pytest

from froide.foirequest.models.message import MessageKind
from froide.foirequest.tests.factories import FoiMessageFactory, FoiRequestFactory
from froide.seeding.templatetags.seeding_tags import is_off_platform, message_kind_label


def render(template_string, **context):
    return Template("{% load seeding_tags %}" + template_string).render(
        Context(context)
    )


@pytest.mark.django_db
def test_import_messages_get_the_fork_label():
    message = FoiMessageFactory.create(kind=MessageKind.IMPORT)

    label = str(message_kind_label(message))

    assert "automatically imported" not in label.lower()
    assert "outside publicinformation.ie" in label


@pytest.mark.django_db
def test_other_kinds_keep_the_upstream_label():
    message = FoiMessageFactory.create(kind=MessageKind.POST)

    assert str(message_kind_label(message)) == str(message.get_kind_display())


@pytest.mark.django_db
def test_a_request_whose_messages_are_all_imports_is_off_platform():
    foirequest = FoiRequestFactory.create()
    FoiMessageFactory.create(request=foirequest, kind=MessageKind.IMPORT)
    FoiMessageFactory.create(
        request=foirequest, kind=MessageKind.IMPORT, is_response=True
    )

    assert is_off_platform(foirequest) is True


@pytest.mark.django_db
def test_a_request_whose_first_message_is_an_import_stays_off_platform():
    """Provenance is sticky: a later real message (e.g. a reply landing on
    the seeded request's live secret_address) must not make the
    off-platform disclosure disappear."""
    foirequest = FoiRequestFactory.create()
    FoiMessageFactory.create(
        request=foirequest, kind=MessageKind.IMPORT, timestamp=timezone.now()
    )
    FoiMessageFactory.create(
        request=foirequest,
        kind=MessageKind.EMAIL,
        timestamp=timezone.now() + timedelta(days=1),
    )

    assert is_off_platform(foirequest) is True


@pytest.mark.django_db
def test_a_request_whose_first_message_is_not_an_import_is_never_off_platform():
    foirequest = FoiRequestFactory.create()
    FoiMessageFactory.create(
        request=foirequest, kind=MessageKind.EMAIL, timestamp=timezone.now()
    )
    FoiMessageFactory.create(
        request=foirequest,
        kind=MessageKind.IMPORT,
        timestamp=timezone.now() + timedelta(days=1),
    )

    assert is_off_platform(foirequest) is False


@pytest.mark.django_db
def test_a_request_with_no_messages_is_not_off_platform():
    assert is_off_platform(FoiRequestFactory.create()) is False


@pytest.mark.django_db
def test_the_notice_renders_only_for_off_platform_requests():
    off_platform = FoiRequestFactory.create()
    FoiMessageFactory.create(request=off_platform, kind=MessageKind.IMPORT)
    normal = FoiRequestFactory.create()
    FoiMessageFactory.create(request=normal, kind=MessageKind.EMAIL)

    snippet = (
        "{% if object|is_off_platform %}"
        '{% include "seeding/off_platform_notice.html" %}{% endif %}'
    )

    assert "outside publicinformation.ie" in render(snippet, object=off_platform)
    assert render(snippet, object=normal).strip() == ""
