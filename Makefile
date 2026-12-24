export DJANGO_SETTINGS_MODULE=froide.settings
export DJANGO_CONFIGURATION=Test
export PYTHONWARNINGS=default

RUN = uv run --no-sync

# macOS: WeasyPrint loads Homebrew's GLib and Pango by name. SIP drops DYLD_*
# variables when running /usr/bin/make, so set it here. Recipe lines that need
# it must not use shell syntax, as /bin/sh drops it again.
ifneq ($(wildcard /opt/homebrew/lib),)
export DYLD_FALLBACK_LIBRARY_PATH = /opt/homebrew/lib
endif

test:
	$(RUN) ruff check
	$(RUN) python manage.py compilemessages -l de -i node_modules -i .venv
	$(RUN) pytest --cov froide/

.PHONY: htmlcov
htmlcov:
	$(RUN) coverage html

backend_dependencies:
	# Upgrade django-filingcabinet in uv.lock, but keep its editable install in the venv
	uv sync --all-extras --inexact --no-install-package django-filingcabinet --upgrade-package django-filingcabinet

frontend_dependencies:
	pnpm update @okfde/filingcabinet

dependencies: backend_dependencies frontend_dependencies

MAKEMESSAGES_OPTS = --ignore public --ignore froide-env --ignore node_modules --ignore htmlcov --add-location file --no-wrap --sort-output --keep-header
MAKEMESSAGES_EXTRA_OPTS =

messagesde:
	$(RUN) python manage.py extendedmakemessages -l de $(MAKEMESSAGES_OPTS) $(MAKEMESSAGES_EXTRA_OPTS)

checkmessagesde:
	$(MAKE) messagesde MAKEMESSAGES_EXTRA_OPTS="--no-untranslated --no-fuzzy"

openapi:
	$(RUN) python manage.py spectacular --file froide/openapi-schema.yaml --validate
	pnpm run openapi

# Same checks locally and in CI (.github/workflows/security.yml). See docs/CI.md.
.PHONY: ci audit-python audit-js secrets
ci: test audit-python audit-js secrets

audit-python:
	uv export --no-hashes --no-emit-project -o /tmp/pi-audit-req.txt
	uvx pip-audit -r /tmp/pi-audit-req.txt --no-deps --disable-pip $(shell sed -e 's/#.*//' -e '/^$$/d' -e 's/^/--ignore-vuln /' .pip-audit-ignore 2>/dev/null)

audit-js:
	pnpm audit --prod --audit-level=critical

secrets:
	gitleaks git --no-banner --redact -c .gitleaks.toml .
