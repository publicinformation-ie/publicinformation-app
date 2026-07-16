# Records on the existing bunny.net zone for publicinformation.ie, wiring the
# SPF/DKIM values out of scaleway_tem_domain.dev's exported attributes, plus the
# static records emailconnect.eu and a normal DMARC policy require.
#
# NOTE: attribute names on scaleway_tem_domain (spf_config, dkim_config.selector,
# dkim_config.public_key) are per the Task 4 plan's reference code and are NOT
# confirmed against live provider docs in this pass — verify against the
# scaleway/scaleway registry docs before running `terraform apply`.

data "bunnynet_dns_zone" "root" {
  domain = "publicinformation.ie"
}

resource "bunnynet_dns_record" "tem_spf" {
  zone  = data.bunnynet_dns_zone.root.id
  type  = "TXT"
  name  = "in"
  value = scaleway_tem_domain.dev.spf_config # confirm exact attribute name in provider docs
}

resource "bunnynet_dns_record" "tem_dkim" {
  zone  = data.bunnynet_dns_zone.root.id
  type  = "TXT"
  name  = "${scaleway_tem_domain.dev.dkim_config.selector}._domainkey.in" # confirm exact attribute names
  value = scaleway_tem_domain.dev.dkim_config.public_key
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
