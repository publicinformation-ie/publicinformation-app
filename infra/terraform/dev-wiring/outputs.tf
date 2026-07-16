# Surfaces the TEM domain's verification status so `terraform apply` output
# tells you when it's safe to move to Step 3 (adding the domain in the
# emailconnect.eu dashboard) — DNS propagation and Scaleway's own verification
# check aren't instant, so re-run `terraform apply` (or check the Scaleway TEM
# console) until this shows verified.
output "tem_domain_status" {
  description = "Verification status of the Scaleway TEM domain (e.g. pending/verified)."
  value       = scaleway_tem_domain.dev.status
}

output "tem_domain_name" {
  description = "The TEM domain name provisioned."
  value       = scaleway_tem_domain.dev.name
}

output "tem_domain_validated" {
  description = "Whether scaleway_tem_domain_validation's check_domain call confirmed DNS verification (true/false). tem_domain_status can lag behind this — this is the authoritative signal."
  value       = scaleway_tem_domain_validation.dev.validated
}
