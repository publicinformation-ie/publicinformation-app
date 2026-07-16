# autoconfig = false: DNS for in.publicinformation.ie lives on bunny.net (dns.tf),
# not delegated to Scaleway — autoconfig only applies when Scaleway hosts the zone itself.
resource "scaleway_tem_domain" "dev" {
  name       = "in.publicinformation.ie"
  accept_tos = true
  autoconfig = false
}

# scaleway_tem_domain's status sits at "unchecked" indefinitely on its own — Scaleway
# does not verify DNS automatically. This resource explicitly triggers and waits for
# that check_domain verification (confirmed against a real apply: without it,
# tem_domain_status stayed "unchecked" after the SPF/DKIM records were live). Depends
# on the SPF/DKIM records so the check doesn't run before DNS actually resolves.
resource "scaleway_tem_domain_validation" "dev" {
  domain_id = scaleway_tem_domain.dev.id
  region    = scaleway_tem_domain.dev.region
  timeout   = 300

  depends_on = [
    bunnynet_dns_record.tem_spf,
    bunnynet_dns_record.tem_dkim,
  ]
}
