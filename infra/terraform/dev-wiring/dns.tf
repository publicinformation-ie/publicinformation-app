# Records on the existing bunny.net zone for publicinformation.ie, wiring the
# SPF/DKIM values out of scaleway_tem_domain.dev's exported attributes, plus the
# static records emailconnect.eu and a normal DMARC policy require.
#
# Attribute names verified against the installed scaleway/scaleway 2.79.0 provider
# schema (`terraform providers schema -json`): dkim_config is a plain string (the
# DKIM value itself), not an object — the provider exposes dkim_name separately as
# the DNS record name to use. The plan's original reference code assumed a nested
# dkim_config.{selector,public_key} object, which does not exist in this provider
# version and fails `terraform validate`.

data "bunnynet_dns_zone" "root" {
  domain = "publicinformation.ie"
}

resource "bunnynet_dns_record" "tem_spf" {
  zone  = data.bunnynet_dns_zone.root.id
  type  = "TXT"
  name  = "in"
  value = scaleway_tem_domain.dev.spf_config
}

resource "bunnynet_dns_record" "tem_dkim" {
  zone = data.bunnynet_dns_zone.root.id
  type = "TXT"
  # dkim_name is Scaleway-computed; confirm at apply time (Step 2) whether bunny.net
  # expects it zone-relative or fully-qualified — the other records here use names
  # relative to the publicinformation.ie zone root.
  name  = scaleway_tem_domain.dev.dkim_name
  value = scaleway_tem_domain.dev.dkim_config
}

resource "bunnynet_dns_record" "inbound_mx" {
  zone     = data.bunnynet_dns_zone.root.id
  type     = "MX"
  name     = "in"
  value    = "mx1.emailconnect.eu"
  priority = 10
}

resource "bunnynet_dns_record" "emailconnect_verify" {
  zone  = data.bunnynet_dns_zone.root.id
  type  = "TXT"
  name  = "in"
  value = "verify-ec=in.publicinformation.ie"
}

resource "bunnynet_dns_record" "dmarc" {
  zone  = data.bunnynet_dns_zone.root.id
  type  = "TXT"
  name  = "_dmarc.in"
  value = "v=DMARC1; p=none; rua=mailto:dave+dmarc@gingertechie.com"
}
