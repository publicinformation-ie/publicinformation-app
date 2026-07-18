terraform {
  required_version = ">= 1.5"
  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "~> 1.45"
    }
    bunnynet = {
      source  = "BunnyWay/bunnynet"
      version = "~> 0.7"
    }
  }
}

provider "hcloud" {
  token = var.hcloud_token
}

provider "bunnynet" {
  api_key = var.bunnynet_api_key
}

resource "hcloud_ssh_key" "vps" {
  name       = "vps-publicinformation-prod"
  public_key = var.ssh_public_key
}

resource "hcloud_server" "vps" {
  name        = "vps-publicinformation-prod"
  server_type = "cx23"
  image       = "ubuntu-24.04"
  location    = "hel1"
  ssh_keys    = [hcloud_ssh_key.vps.id]

  labels = {
    role    = "vps"
    project = "publicinformation-prod"
  }
}

resource "hcloud_volume" "data" {
  name     = "vps-data-publicinformation-prod"
  size     = var.volume_size_gb
  location = "hel1"
  format   = "ext4"
}

resource "hcloud_volume_attachment" "data" {
  volume_id = hcloud_volume.data.id
  server_id = hcloud_server.vps.id
  automount = false
}
