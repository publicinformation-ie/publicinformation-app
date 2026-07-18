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

data "hcloud_ssh_key" "vps" {
  name = "publicinformation-deploy"
}

resource "hcloud_server" "vps" {
  name        = "vps-publicinformation-prod"
  server_type = "cx23"
  image       = "ubuntu-24.04"
  location    = "hel1"
  ssh_keys    = [data.hcloud_ssh_key.vps.id]

  labels = {
    role    = "vps"
    project = "publicinformation-prod"
  }

  # ssh_keys is not readable back from the Hetzner API on an existing server,
  # so a fresh/imported state always shows drift here. Ignoring it avoids
  # Terraform wanting to destroy/recreate a live production server over an
  # attribute it can never actually reconcile.
  lifecycle {
    ignore_changes = [ssh_keys]
  }
}

resource "hcloud_volume" "data" {
  name     = "vps-data-publicinformation-prod"
  size     = var.volume_size_gb
  location = "hel1"
  format   = "ext4"

  # format only applies at volume creation; on an existing volume with live
  # data, don't let Terraform issue any update touching this.
  lifecycle {
    ignore_changes = [format]
  }
}

resource "hcloud_volume_attachment" "data" {
  volume_id = hcloud_volume.data.id
  server_id = hcloud_server.vps.id
  automount = false
}
