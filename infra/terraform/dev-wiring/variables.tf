variable "scaleway_access_key" {
  description = "Scaleway API access key (IAM API key)."
  type        = string
  sensitive   = true
}

variable "scaleway_secret_key" {
  description = "Scaleway API secret key (IAM API key)."
  type        = string
  sensitive   = true
}

variable "scaleway_project_id" {
  description = "Scaleway project ID that owns the TEM domain."
  type        = string
  sensitive   = true
}

variable "bunnynet_api_key" {
  description = "bunny.net API key with DNS zone edit access for publicinformation.ie."
  type        = string
  sensitive   = true
}
