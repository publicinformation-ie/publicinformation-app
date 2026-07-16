# Surfaces the TEM domain's verification status so `terraform apply` output
# tells you when it's safe to move to Step 3 (adding the domain in the
# emailconnect.eu dashboard) — DNS propagation and Scaleway's own verification
# check aren't instant, so re-run `terraform apply` (or check the Scaleway TEM
# console) until this shows verified.
output "tem_domain_status" {
  description = "Verification status of the Scaleway TEM domain (e.g. pending/verified) — confirm exact attribute name against provider docs."
  value       = scaleway_tem_domain.dev.status
}

output "tem_domain_name" {
  description = "The TEM domain name provisioned."
  value       = scaleway_tem_domain.dev.name
}
