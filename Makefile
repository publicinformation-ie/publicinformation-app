export DJANGO_SETTINGS_MODULE=froide.settings
export DJANGO_CONFIGURATION=Test
export PYTHONWARNINGS=default

test:
	ruff check
	pytest --cov froide/

.PHONY: htmlcov
htmlcov:
	coverage html

backend_dependencies:
	uv sync --upgrade-package django-filingcabinet

frontend_dependencies:
	pnpm update @okfde/filingcabinet

dependencies: backend_dependencies frontend_dependencies

messagesde:
	python manage.py extendedmakemessages -l de --ignore public --ignore froide-env --ignore node_modules --ignore htmlcov --add-location file --no-wrap --sort-output --keep-header

openapi:
	python manage.py spectacular --file froide/openapi-schema.yaml --validate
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
