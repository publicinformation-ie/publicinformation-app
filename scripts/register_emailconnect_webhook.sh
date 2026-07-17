#!/usr/bin/env bash
# Registers the emailconnect.eu webhook + catchall alias via their atomic
# POST /api/webhooks/alias endpoint (creates the webhook + alias together,
# so it can't half-succeed) instead of the dashboard form.
#
# The webhook URL below carries NO secret (security review F2 -- a token in
# the URL leaks to logs/history/referrers). Django instead authenticates the
# request via an "Authorization: Bearer <token>" header, which the atomic API
# endpoint has no documented field for -- so after this script succeeds you
# MUST also add that header by hand in the emailconnect.eu dashboard:
#   Domain -> the webhook this script just created -> "Custom headers" ->
#   name "Authorization", value "Bearer <the same EMAILCONNECT_WEBHOOK_TOKEN>".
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
# subdomain each run. Re-running does NOT remove the custom header you added
# by hand; the atomic endpoint updates the existing webhook's URL in place.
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
    \"webhook_url\": \"${BASE_URL}/api/emailconnect-webhook/\"
  }"

echo
echo "Webhook registered with NO auth header yet. Now add it by hand:"
echo "  emailconnect.eu dashboard -> this webhook -> Custom headers ->"
echo "  name: Authorization  value: Bearer <EMAILCONNECT_WEBHOOK_TOKEN>"
