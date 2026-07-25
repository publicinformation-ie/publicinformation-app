"""Test configuration for practice app tests."""

import pytest


@pytest.fixture(autouse=True, scope="function")
def _cleanup_foirequest_data(db):
    """Clean up FoiRequest data between tests.

    Test fixtures that create FoiRequest objects without specifying secret_address
    will default to empty string, violating the unique constraint if another request
    with the same empty address already exists. Clean the table before each test.
    """
    from froide.foirequest.models import FoiRequest

    # Delete all FoiRequest data before the test
    FoiRequest.objects.all().delete()
    # Explicitly delete any with empty secret_address
    FoiRequest.objects.filter(secret_address="").delete()

    yield
