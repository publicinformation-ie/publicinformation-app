import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_naive, make_aware

from froide.foirequest.models.request import Resolution
from froide.publicbody.models import PublicBody

REQUIRED_FIELDS = (
    "reference",
    "title",
    "public_body",
    "request_date",
    "request_text",
    "response_date",
    "response_text",
    "resolution",
)


class ManifestError(Exception):
    """A manifest is malformed or unresolvable. Raised before any DB write."""


@dataclass
class Manifest:
    path: Path
    data: dict

    @property
    def reference(self) -> str:
        return self.data["reference"]

    @property
    def title(self) -> str:
        return self.data["title"]

    @property
    def attachment_paths(self) -> list[Path]:
        return [
            (self.path.parent / p).resolve() if not Path(p).is_absolute() else Path(p)
            for p in self.data.get("attachments", [])
        ]


def load_manifests(directory: Path) -> list[Manifest]:
    directory = Path(directory)
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise ManifestError(f"No *.json manifests found in {directory}")

    manifests = []
    seen: dict[str, Path] = {}
    for path in paths:
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise ManifestError(f"{path.name}: invalid JSON ({exc})") from None
        _validate(path, data)
        reference = data["reference"]
        if reference in seen:
            raise ManifestError(
                f"Duplicate reference {reference!r} in {path.name} and "
                f"{seen[reference].name}"
            )
        seen[reference] = path
        manifests.append(Manifest(path=path, data=data))
    return manifests


def _validate(path: Path, data: dict) -> None:
    for field in REQUIRED_FIELDS:
        if field not in data:
            raise ManifestError(f"{path.name}: Missing required field: {field}")
    if data["resolution"] not in Resolution.values:
        raise ManifestError(
            f"{path.name}: resolution must be one of {Resolution.values}, "
            f"got {data['resolution']!r}"
        )
    for field in ("request_date", "response_date"):
        parse_dt(data[field], context=f"{path.name}: {field}")


def parse_dt(value, context: str = "datetime") -> datetime:
    dt = parse_datetime(value) if isinstance(value, str) else None
    if dt is None:
        try:
            dt = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            raise ManifestError(f"{context}: could not parse {value!r}") from None
    if is_naive(dt):
        dt = make_aware(dt)
    return dt


def resolve_public_body(ident) -> PublicBody:
    qs = PublicBody.non_filtered_objects.all()
    if str(ident).isdigit():
        try:
            return qs.get(pk=int(ident))
        except PublicBody.DoesNotExist:
            pass
    exact = list(qs.filter(name__iexact=ident)[:2])
    if len(exact) == 1:
        return exact[0]

    matches = list(qs.filter(name__icontains=ident)[:10])
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ManifestError(f"No PublicBody matching {ident!r}")
    names = ", ".join(f"{m.name!r} (pk={m.pk})" for m in matches)
    raise ManifestError(f"Ambiguous public_body {ident!r}, matches: {names}")
