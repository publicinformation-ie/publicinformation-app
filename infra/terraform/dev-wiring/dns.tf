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
  zone = data.bunnynet_dns_zone.root.id
  type = "TXT"
  name = "in"
  # spf_config is only the mechanism snippet ("include:_spf.tem.scaleway.com"), not
  # a full record — confirmed against a real apply, where the Scaleway console
  # flagged the record as wrong. spf_value is the complete "v=spf1 ... -all" string.
  value = scaleway_tem_domain.dev.spf_value
}

resource "bunnynet_dns_record" "tem_dkim" {
  zone = data.bunnynet_dns_zone.root.id
  type = "TXT"
  # dkim_name comes back from Scaleway fully-qualified with a trailing dot
  # (e.g. "<selector>._domainkey.in.publicinformation.ie."), but bunny.net's `name`
  # is zone-relative like every other record here ("in", "_dmarc.in") — bunny.net
  # appends the zone itself. Passing the FQDN as-is created a record with the zone
  # doubled on the end and also tripped a provider consistency error over the
  # trailing dot (confirmed via `terraform apply` against real credentials:
  # bunnynet_dns_record.tem_dkim ended up tainted with name
  # ".../_domainkey.in.publicinformation.ie", i.e. zone-suffixed twice once
  # bunny.net appends "publicinformation.ie" again). Strip both to get the
  # zone-relative name the other records use.
  name  = trimsuffix(trimsuffix(scaleway_tem_domain.dev.dkim_name, "."), ".${data.bunnynet_dns_zone.root.domain}")
  value = scaleway_tem_domain.dev.dkim_config
}

resource "bunnynet_dns_record" "inbound_mx" {
  zone     = data.bunnynet_dns_zone.root.id
  type     = "MX"
  name     = "in"
  value    = "mail.emailaddress.ie"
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
