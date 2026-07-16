# autoconfig = false: DNS for in.publicinformation.ie lives on bunny.net (dns.tf),
# not delegated to Scaleway — autoconfig only applies when Scaleway hosts the zone itself.
resource "scaleway_tem_domain" "dev" {
  name       = "in.publicinformation.ie"
  accept_tos = true
  autoconfig = false
}
