"""HTTP client for the shared search gateway (app-requests scope)."""

import logging
import time
from dataclasses import dataclass, field
from urllib.parse import quote

from django.conf import settings

import requests

logger = logging.getLogger(__name__)

SCOPE = "app-requests"
MAX_QUERY_LENGTH = 200
MAX_MATCHES = 200
PAGE_SIZE = 50
TOTAL_TIMEOUT = 3.0


class SearchGatewayError(Exception):
    def __init__(self, message, status_code=None, detail=None, errors=None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail
        self.errors = errors


class SearchGatewayUnavailable(SearchGatewayError):
    """The search gateway could not answer; safe to show as unavailable."""


class SearchGatewayIngestError(SearchGatewayError):
    """A write to the search gateway failed."""


@dataclass
class SearchResult:
    ids: list[int] = field(default_factory=list)
    highlights: dict[int, str] = field(default_factory=dict)
    capped: bool = False


def is_search_configured():
    return bool(settings.SEARCH_GATEWAY_URL and settings.SEARCH_GATEWAY_READ_KEY)


def is_ingest_configured():
    return bool(settings.SEARCH_GATEWAY_URL and settings.SEARCH_GATEWAY_INGEST_KEY)


def parse_document_id(value):
    if not isinstance(value, str):
        return None
    prefix = SCOPE + ":"
    if not value.startswith(prefix):
        return None
    raw = value[len(prefix) :]
    try:
        pk = int(raw)
    except ValueError:
        return None
    return pk if pk > 0 else None


class SearchGatewayClient:
    def __init__(
        self,
        base_url=None,
        read_key=None,
        timeout=TOTAL_TIMEOUT,
        session=None,
        clock=time.monotonic,
    ):
        base_url = settings.SEARCH_GATEWAY_URL if base_url is None else base_url
        read_key = settings.SEARCH_GATEWAY_READ_KEY if read_key is None else read_key
        self.base_url = (base_url or "").rstrip("/")
        self.read_key = read_key or ""
        self.timeout = timeout
        self.session = session or requests
        self.clock = clock

    def search(self, query):
        if not self.base_url or not self.read_key:
            raise SearchGatewayUnavailable("search gateway is not configured")

        query = (query or "")[:MAX_QUERY_LENGTH]
        deadline = self.clock() + self.timeout
        url = self.base_url + "/v1/search"
        headers = {"Authorization": "Bearer %s" % self.read_key}

        ids = []
        highlights = {}
        seen = set()
        total = None
        page = 1
        max_pages = MAX_MATCHES // PAGE_SIZE

        while page <= max_pages and len(ids) < MAX_MATCHES:
            remaining = deadline - self.clock()
            if remaining <= 0:
                logger.warning("search gateway request timed out")
                raise SearchGatewayUnavailable("search gateway timed out")
            params = {
                "q": query,
                "scope": SCOPE,
                "page": page,
                "pageSize": PAGE_SIZE,
            }
            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=remaining,
                )
            except requests.RequestException as exc:
                logger.warning(
                    "search gateway request failed: %s", exc.__class__.__name__
                )
                raise SearchGatewayUnavailable("search gateway request failed") from exc

            if response.status_code != 200:
                logger.warning("search gateway returned HTTP %s", response.status_code)
                raise SearchGatewayUnavailable("search gateway returned an error")

            try:
                payload = response.json()
            except ValueError as exc:
                logger.warning("search gateway returned invalid JSON")
                raise SearchGatewayUnavailable(
                    "search gateway returned invalid JSON"
                ) from exc

            try:
                results = payload["results"]
                total = payload["total"]
            except (KeyError, TypeError) as exc:
                logger.warning("search gateway returned an unexpected response")
                raise SearchGatewayUnavailable(
                    "search gateway returned an unexpected response"
                ) from exc
            if not isinstance(results, list) or not isinstance(total, int):
                logger.warning("search gateway returned an unexpected response")
                raise SearchGatewayUnavailable(
                    "search gateway returned an unexpected response"
                )

            if not results:
                break

            for hit in results:
                if not isinstance(hit, dict):
                    continue
                pk = parse_document_id(hit.get("id"))
                if pk is None or pk in seen:
                    continue
                seen.add(pk)
                ids.append(pk)
                highlight = hit.get("highlight")
                if isinstance(highlight, str):
                    highlights[pk] = highlight
                if len(ids) >= MAX_MATCHES:
                    break

            if len(results) < PAGE_SIZE:
                break
            if total is not None and len(ids) >= total:
                break
            page += 1

        capped = bool(ids) and total is not None and total > len(ids)
        return SearchResult(ids=ids, highlights=highlights, capped=capped)


class IngestGatewayClient:
    """Write and rebuild calls for the app-requests scope."""

    def __init__(
        self,
        base_url=None,
        ingest_key=None,
        timeout=20,
        session=None,
    ):
        base_url = settings.SEARCH_GATEWAY_URL if base_url is None else base_url
        ingest_key = (
            settings.SEARCH_GATEWAY_INGEST_KEY if ingest_key is None else ingest_key
        )
        self.base_url = (base_url or "").rstrip("/")
        self.ingest_key = ingest_key or ""
        self.timeout = timeout
        self.session = session or requests
        if not self.base_url or not self.ingest_key:
            raise SearchGatewayIngestError("search gateway ingest is not configured")

    @property
    def scope_url(self):
        return "%s/v1/scopes/%s" % (self.base_url, SCOPE)

    @property
    def headers(self):
        return {"Authorization": "Bearer %s" % self.ingest_key}

    def _raise_for_response(self, response, expected=(200,)):
        if response.status_code in expected:
            return
        detail = None
        try:
            payload = response.json()
            if isinstance(payload, dict):
                detail = payload.get("detail")
        except ValueError:
            pass
        logger.warning("search gateway ingest returned HTTP %s", response.status_code)
        raise SearchGatewayIngestError(
            "search gateway returned an error",
            status_code=response.status_code,
            detail=detail,
        )

    def _request(self, method, path, **kwargs):
        url = self.scope_url + path
        try:
            return self.session.request(
                method,
                url,
                headers=self.headers,
                timeout=self.timeout,
                **kwargs,
            )
        except requests.RequestException as exc:
            logger.warning(
                "search gateway ingest request failed: %s",
                exc.__class__.__name__,
            )
            raise SearchGatewayIngestError("search gateway request failed") from exc

    def upsert(self, documents, target="live"):
        response = self._request(
            "POST",
            "/documents",
            params={"target": target},
            json=documents,
        )
        self._raise_for_response(response)
        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning("search gateway ingest returned invalid JSON")
            raise SearchGatewayIngestError(
                "search gateway returned invalid JSON"
            ) from exc
        errors = payload.get("errors") if isinstance(payload, dict) else None
        if errors:
            logger.warning("search gateway rejected %d document(s)", len(errors))
            raise SearchGatewayIngestError(
                "search gateway rejected documents", errors=errors
            )
        return payload

    def delete(self, document_id):
        response = self._request(
            "DELETE",
            "/documents/%s" % quote(document_id, safe=""),
        )
        self._raise_for_response(response, expected=(200, 204))

    def start_rebuild(self):
        response = self._request("POST", "/rebuild/start")
        self._raise_for_response(response)
        return response.json()

    def commit_rebuild(self):
        response = self._request("POST", "/rebuild/commit")
        self._raise_for_response(response, expected=(200, 202))
        try:
            return response.json()
        except ValueError:
            return {}

    def abort_rebuild(self):
        response = self._request("POST", "/rebuild/abort")
        self._raise_for_response(response, expected=(200, 204))

    def rebuild_status(self):
        response = self._request("GET", "/rebuild")
        self._raise_for_response(response)
        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning("search gateway rebuild status returned invalid JSON")
            raise SearchGatewayIngestError(
                "search gateway returned invalid JSON"
            ) from exc
        if not isinstance(payload, dict):
            raise SearchGatewayIngestError(
                "search gateway returned an unexpected response"
            )
        return payload
