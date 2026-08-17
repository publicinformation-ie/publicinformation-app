from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse

import pytest

from froide.foirequest.models import FoiRequest
from froide.practice.predicates import get_practice_body
from froide.publicbody.documents import PublicBodyDocument
from froide.publicbody.models import Jurisdiction, PublicBody
from froide.publicbody.views import PublicBodySitemap


@pytest.fixture
def seeded(db):
    Jurisdiction.objects.create(name="Ireland", slug="ireland")
    call_command("seed_practice_body")
    return get_practice_body()


@pytest.fixture
def real_body(db):
    jurisdiction = Jurisdiction.objects.get(slug="ireland")
    return PublicBody.objects.create(
        name="Department of Real Things",
        slug="department-of-real-things",
        email="foi@example.invalid",
        confirmed=True,
        jurisdiction=jurisdiction,
        site_id=1,
    )


def test_practice_body_is_not_indexed(seeded):
    assert PublicBodyDocument().should_index_object(seeded) is False


def test_real_confirmed_body_is_still_indexed(seeded, real_body):
    assert PublicBodyDocument().should_index_object(real_body) is True


def test_unconfirmed_real_body_is_still_not_indexed(seeded, real_body):
    real_body.confirmed = False
    assert PublicBodyDocument().should_index_object(real_body) is False


def test_homepage_body_count_excludes_the_practice_body(seeded, real_body, client):
    # index is @cache_anonymous_page'd; clear so an earlier test's hit
    # doesn't serve a stale response here.
    cache.clear()
    response = client.get(reverse("index"))
    assert response.context["pbcount"] == 1


def test_homepage_body_count_counts_confirmed_bodies_without_email(
    seeded, real_body, client
):
    # The directory shows every confirmed body, whether or not a usable
    # email is known, so the homepage stat must count email-less bodies too.
    jurisdiction = Jurisdiction.objects.get(slug="ireland")
    PublicBody.objects.create(
        name="Directory of Unreachable Things",
        slug="directory-of-unreachable-things",
        email="",
        confirmed=True,
        jurisdiction=jurisdiction,
        site_id=1,
    )
    cache.clear()
    response = client.get(reverse("index"))
    assert response.context["pbcount"] == 2


def test_search_index_queryset_includes_confirmed_bodies_without_email(
    seeded, real_body
):
    jurisdiction = Jurisdiction.objects.get(slug="ireland")
    emailless = PublicBody.objects.create(
        name="Directory of Unreachable Things",
        slug="directory-of-unreachable-things",
        email="",
        confirmed=True,
        jurisdiction=jurisdiction,
        site_id=1,
    )
    qs = PublicBodyDocument().get_queryset()
    assert qs.filter(pk=emailless.pk).exists()
    assert emailless.pk in qs.values_list("pk", flat=True)


def test_homepage_foi_count_excludes_practice_requests(
    seeded, real_body, django_user_model, client
):
    user = django_user_model.objects.create_user(
        username="learner2", email="learner2@example.invalid", password="x"
    )
    FoiRequest.objects.create(
        title="Practice run",
        slug="practice-run",
        secret_address="practice-run@example.invalid",
        user=user,
        public_body=seeded,
        public=False,
        visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER,
        site_id=1,
    )
    FoiRequest.objects.create(
        title="Real request",
        slug="real-request",
        secret_address="real-request@example.invalid",
        user=user,
        public_body=real_body,
        public=True,
        visibility=FoiRequest.VISIBILITY.VISIBLE_TO_PUBLIC,
        site_id=1,
    )
    cache.clear()
    response = client.get(reverse("index"))
    assert response.context["foicount"] == 1


def test_jurisdiction_body_count_excludes_the_practice_body(seeded, real_body, client):
    # show_jurisdiction is @cache_anonymous_page'd too; same cache-poisoning
    # risk as the homepage test above.
    cache.clear()
    response = client.get(
        reverse("publicbody-show_jurisdiction", kwargs={"slug": "ireland"})
    )
    assert response.context["pb_count"] == 1


def test_sitemap_excludes_the_practice_body(seeded, real_body):
    slugs = {pb.slug for pb in PublicBodySitemap().items()}
    assert seeded.slug not in slugs
    assert real_body.slug in slugs


def test_api_list_excludes_the_practice_body(seeded, real_body, client):
    response = client.get(reverse("api:publicbody-list"))
    assert response.status_code == 200
    slugs = {obj["slug"] for obj in response.json()["objects"]}
    assert seeded.slug not in slugs
    assert real_body.slug in slugs


def test_api_detail_for_the_practice_body_is_404(seeded, client):
    response = client.get(reverse("api:publicbody-detail", kwargs={"pk": seeded.pk}))
    assert response.status_code == 404


def test_practice_requests_do_not_count_against_the_throttle(
    seeded, real_body, django_user_model
):
    user = django_user_model.objects.create_user(
        username="learner", email="learner@example.invalid", password="x"
    )
    for i in range(3):
        FoiRequest.objects.create(
            title=f"Practice {i}",
            slug=f"practice-{i}",
            secret_address=f"practice-{i}@example.invalid",
            user=user,
            public_body=seeded,
            public=False,
            site_id=1,
        )
    FoiRequest.objects.create(
        title="Real one",
        slug="real-one",
        secret_address="real-one@example.invalid",
        user=user,
        public_body=real_body,
        public=True,
        site_id=1,
    )

    qs, date_param = FoiRequest.objects.get_throttle_filter(
        FoiRequest.objects.all(), user
    )
    assert qs.count() == 1
    assert date_param == "created_at"
