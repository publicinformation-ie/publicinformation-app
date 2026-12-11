import json
from unittest import mock

from django.urls import reverse

import pytest


@pytest.mark.django_db
def test_reconciliation_returns_empty_results_when_elasticsearch_errors(client):
    with mock.patch(
        "django_elasticsearch_dsl.search.Search.execute",
        side_effect=ConnectionError("no Elasticsearch"),
    ) as execute:
        response = client.post(
            reverse("api:publicbody-reconciliation"),
            {"queries": json.dumps({"q0": {"query": "Finance"}})},
        )

    assert response.status_code == 200
    assert response.json() == {"q0": {"result": []}}
    execute.assert_called_once()


@pytest.mark.django_db
@pytest.mark.parametrize("query", [{"query": ""}, {}], ids=["empty", "missing"])
def test_reconciliation_without_query_returns_empty_results(client, query):
    response = client.post(
        reverse("api:publicbody-reconciliation"),
        {"queries": json.dumps({"q0": query})},
    )

    assert response.status_code == 200
    assert response.json() == {"q0": {"result": []}}
