# Mail-safe environment for the authenticated mobile audit.
# Source it (do not execute it) in every shell that runs the audit server, the
# audit harness or the overflow check, so they all read the same settings:
#
#   source scripts/mobile-audit-env.sh
#
# See docs/MOBILE_RESPONSIVENESS_AUDIT.md for what each setting guarantees.

if [ -f .venv/bin/activate ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

# macOS Homebrew libraries (see AGENTS.md); harmless elsewhere.
export GDAL_LIBRARY_PATH=${GDAL_LIBRARY_PATH:-/opt/homebrew/opt/gdal/lib/libgdal.dylib}
export GEOS_LIBRARY_PATH=${GEOS_LIBRARY_PATH:-/opt/homebrew/opt/geos/lib/libgeos_c.dylib}
export MAGICK_HOME=${MAGICK_HOME:-/opt/homebrew/opt/imagemagick}

export DJANGO_SETTINGS_MODULE=froide.settings
export DJANGO_CONFIGURATION=Dev

# Production frontend build: FRONTEND_DEBUG follows DEBUG. Run `pnpm build`
# first and start runserver with --insecure so it serves the static files.
export DJANGO_DEBUG=False
export DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

# Outbound FOI mail: sandbox gate on, nothing allowlisted, loopback host.
# Django's SMTP backend connects before the gate filters recipients, so the
# host must be loopback (optionally a local sink: scripts/smtp-sink.py).
export DJANGO_FOI_REAL_BODY_SENDING_ENABLED=False
export DJANGO_FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS=""
export DJANGO_FOI_EMAIL_HOST=127.0.0.1
export DJANGO_FOI_EMAIL_PORT=2525
export DJANGO_FOI_EMAIL_USE_TLS=False

# General Django mail: written to files, never sent.
export DJANGO_EMAIL_BACKEND=django.core.mail.backends.filebased.EmailBackend
export DJANGO_EMAIL_FILE_PATH=${DJANGO_EMAIL_FILE_PATH:-/tmp/audit-mail}
export DJANGO_EMAIL_HOST=""

# Credentials are deliberately NOT exported here: setting
# MOBILE_AUDIT_AUTH_USER/PASSWORD switches `pnpm audit:mobile` to authenticated
# mode, so pass them only on the command that should log in.
