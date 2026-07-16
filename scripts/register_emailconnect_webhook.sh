#!/usr/bin/env bash
# Registers the emailconnect.eu webhook + catchall alias for the dev ngrok
# tunnel via their atomic POST /api/webhooks/alias endpoint (creates the
# webhook + alias together, so it can't half-succeed) instead of the
# dashboard form.
#
# Prereqs: the domain must already be added in the emailconnect.eu dashboard
# (Task 4 Step 3 — no API for that step) and `ngrok http 8000` must be
# running so you have a fresh NGROK_URL.
#
# Usage:
#   chmod +x scripts/register_emailconnect_webhook.sh
#   EMAILCONNECT_API_KEY=<from the emailconnect.eu dashboard> \
#   EMAILCONNECT_DOMAIN_ID=<from dashboard> \
#   NGROK_URL=https://<your-ngrok-subdomain>.ngrok-free.app \
#   EMAILCONNECT_WEBHOOK_TOKEN=<generate with: python -c "import secrets; print(secrets.token_urlsafe(32))"> \
#     ./scripts/register_emailconnect_webhook.sh
#
# Re-run whenever the tunnel restarts — ngrok's free tier reassigns the
# subdomain each run.
set -euo pipefail

: "${EMAILCONNECT_API_KEY:?set EMAILCONNECT_API_KEY first}"
: "${EMAILCONNECT_DOMAIN_ID:?set EMAILCONNECT_DOMAIN_ID — find it in the emailconnect.eu dashboard after Step 3}"
: "${NGROK_URL:?set NGROK_URL to the https://*.ngrok-free.app base printed by ngrok}"
: "${EMAILCONNECT_WEBHOOK_TOKEN:?set EMAILCONNECT_WEBHOOK_TOKEN — the same value the Django app reads from its environment}"

curl -sS -X POST https://app.emailconnect.eu/api/webhooks/alias \
  -H "X-API-KEY: ${EMAILCONNECT_API_KEY}" \
  -H "Content-Type: application/json" \
  -d "{
    \"domain_id\": \"${EMAILCONNECT_DOMAIN_ID}\",
    \"aliasType\": \"catchall\",
    \"webhook_url\": \"${NGROK_URL}/api/emailconnect-webhook/${EMAILCONNECT_WEBHOOK_TOKEN}/\"
  }"
