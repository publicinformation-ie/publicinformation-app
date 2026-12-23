import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from froide.search_gateway.client import (
    SearchGatewayError,
    is_ingest_configured,
)
from froide.search_gateway.sync import SyncError, collect_documents, sync_requests
from froide.search_gateway.tasks import search_gateway_lock


class Command(BaseCommand):
    help = (
        "Replace the app-requests search gateway scope with all currently "
        "listable public requests."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help=(
                "Print the records a sync would send, as JSON, for review. "
                "Contacts no gateway and needs no gateway settings."
            ),
        )

    def dry_run(self):
        # Building a document can save the request (get_description), so
        # roll everything back. This also drops any on_commit callbacks.
        with transaction.atomic():
            documents = collect_documents() or []
            transaction.set_rollback(True)
        self.stdout.write(json.dumps(documents, indent=2, ensure_ascii=False))
        self.stderr.write(
            "Dry run: %d records, nothing sent." % len(documents), lambda line: line
        )

    def handle(self, *args, **options):
        if options["dry_run"]:
            self.dry_run()
            return
        if not is_ingest_configured():
            raise CommandError("Search gateway ingest is not configured.")
        with search_gateway_lock() as acquired:
            if not acquired:
                raise CommandError(
                    "Another search gateway update or rebuild is running."
                )
            try:
                summary = sync_requests()
            except (SearchGatewayError, SyncError) as exc:
                raise CommandError(str(exc)) from exc
        if summary.get("outcome") == "empty":
            self.stdout.write(
                "No listable requests; removed %d records." % summary.get("deleted", 0)
            )
        else:
            self.stdout.write("Committed %d documents." % summary.get("documents", 0))
