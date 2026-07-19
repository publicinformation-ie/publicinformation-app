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
}
