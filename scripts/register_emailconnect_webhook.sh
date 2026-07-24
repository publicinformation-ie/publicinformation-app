#!/usr/bin/env bash
# Registers the emailconnect.eu webhook + catchall alias via their atomic
# POST /api/webhooks/alias endpoint (creates the webhook + alias together,
# so it can't half-succeed) instead of the dashboard form.
#
# Auth token rides in the webhook URL's query string (?token=...). This was
# originally a header (Authorization: Bearer <token>, see security review
# F2), but emailconnect's free tier can't attach custom headers to webhook
# deliveries -- only paid tiers support that -- discovered while doing prod
# inbound verification (2026-07-24). A query-string token has the same
# residual risk the F2 finding raised for URL-embedded tokens (logs/history),
# but this deployment's Caddy has no access log configured at all, so that
# specific leak vector doesn't apply here today.
#
# Prereqs: the domain must already be added in the emailconnect.eu dashboard
# (no API for that step) and, for dev, `ngrok http 8000` must be running so
# you have a fresh BASE_URL.
#
# Usage:
#   chmod +x scripts/register_emailconnect_webhook.sh
#   EMAILCONNECT_API_KEY=<from the emailconnect.eu dashboard> \
#   EMAILCONNECT_DOMAIN_ID=<from dashboard> \
#   BASE_URL=https://<your-ngrok-subdomain>.ngrok-free.app \
#   EMAILCONNECT_WEBHOOK_TOKEN=<generate with: python -c "import secrets; print(secrets.token_urlsafe(32))"> \
#     ./scripts/register_emailconnect_webhook.sh
#
# Re-run whenever the tunnel restarts -- ngrok's free tier reassigns the
# subdomain each run. The atomic endpoint updates the existing webhook's URL
# in place, so re-running naturally refreshes the token too if you rotate it.
set -euo pipefail

: "${EMAILCONNECT_API_KEY:?set EMAILCONNECT_API_KEY first}"
: "${EMAILCONNECT_DOMAIN_ID:?set EMAILCONNECT_DOMAIN_ID — find it in the emailconnect.eu dashboard after Step 3}"
: "${BASE_URL:?set BASE_URL to the site base, e.g. https://<your-ngrok-subdomain>.ngrok-free.app or https://publicinformation.ie}"
: "${EMAILCONNECT_WEBHOOK_TOKEN:?set EMAILCONNECT_WEBHOOK_TOKEN — the same value the Django app reads from its environment}"

curl -sS -X POST https://app.emailconnect.eu/api/webhooks/alias \
  -H "X-API-KEY: ${EMAILCONNECT_API_KEY}" \
  -H "Content-Type: application/json" \
  -d "{
    \"domain_id\": \"${EMAILCONNECT_DOMAIN_ID}\",
    \"aliasType\": \"catchall\",
    \"webhook_url\": \"${BASE_URL}/api/emailconnect-webhook/?token=${EMAILCONNECT_WEBHOOK_TOKEN}\"
  }"

echo
echo "Webhook registered with the token in its URL query string -- no manual"
echo "dashboard step needed (emailconnect's free tier can't do custom headers)."
