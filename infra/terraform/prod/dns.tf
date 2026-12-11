data "bunnynet_dns_zone" "root" {
  domain = "publicinformation.ie"
}

resource "bunnynet_dns_record" "apex" {
  zone  = data.bunnynet_dns_zone.root.id
  name  = ""
  type  = "CNAME"
  value = "publicinformation.b-cdn.net"
  ttl   = 300
}

resource "bunnynet_dns_record" "www" {
  zone  = data.bunnynet_dns_zone.root.id
  name  = "www"
  type  = "CNAME"
  value = "publicinformation.b-cdn.net"
  ttl   = 300
}

resource "bunnynet_dns_record" "foi" {
  zone  = data.bunnynet_dns_zone.root.id
  name  = "foi"
  type  = "A"
  value = hcloud_server.vps.ipv4_address
  ttl   = 300

  # Explicit so future dashboard toggles show as plan drift instead of
  # silently taking effect — a prior incident where this flag was flipped
  # outside Terraform caused an infinite self-redirect on
  # foi.publicinformation.ie, invisible to `terraform plan` since the
  # attribute wasn't declared here at the time.
  #
  # Re-enabled 2026-07-20 for Bunny CDN acceleration/bot-protection; Bunny
  # auto-provisions an `accelerated_pullzone` (computed, not declared here)
  # when this is true. Verified via curl/dig immediately after apply: no
  # redirect loop, HTTP 200, DNS still resolves directly to the origin IP.
  accelerated = true
}

# Self-hosted Bugsink. Accelerated like foi: UFW only admits Bunny edges on
# 80/443, so a non-accelerated record would be unreachable.
resource "bunnynet_dns_record" "bugsink" {
  zone        = data.bunnynet_dns_zone.root.id
  name        = "bugsink"
  type        = "A"
  value       = hcloud_server.vps.ipv4_address
  ttl         = 300
  accelerated = true
}

# Shared search gateway (Ansible `search` role, PR #17). Accelerated like
# bugsink/foi: UFW only admits Bunny edges on 80/443, and Caddy terminates
# the origin side. The gateway itself only listens on loopback.
resource "bunnynet_dns_record" "search_api" {
  zone        = data.bunnynet_dns_zone.root.id
  name        = "search-api"
  type        = "A"
  value       = hcloud_server.vps.ipv4_address
  ttl         = 300
  accelerated = true
}
