variable "hcloud_token" {
  type      = string
  sensitive = true
}

variable "bunnynet_api_key" {
  type      = string
  sensitive = true
}

variable "ssh_public_key" {
  type = string
}

variable "volume_size_gb" {
  type    = number
  default = 40
}
