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

resource "bunnynet_dns_record" "app" {
  zone  = data.bunnynet_dns_zone.root.id
  name  = "app"
  type  = "A"
  value = hcloud_server.vps.ipv4_address
  ttl   = 300

  # Pinned explicitly after an incident where this flag was toggled to true
  # outside Terraform (via the Bunny.net dashboard), which is invisible to
  # `terraform plan` since the attribute wasn't declared here — the resulting
  # drift caused an infinite self-redirect on app.publicinformation.ie.
  # Declaring it here means any future toggle in the dashboard shows up as
  # plan drift instead of silently taking effect.
  accelerated = false
}
