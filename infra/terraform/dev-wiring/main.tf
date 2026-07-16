terraform {
  required_providers {
    scaleway = {
      source  = "scaleway/scaleway"
      version = "~> 2.45" # confirm exact version constraint against registry docs before apply
    }
    bunnynet = {
      source  = "BunnyWay/bunnynet"
      version = "~> 0.7" # confirm exact version constraint against registry docs before apply
    }
  }
}

provider "scaleway" {
  access_key = var.scaleway_access_key
  secret_key = var.scaleway_secret_key
  project_id = var.scaleway_project_id
  region     = "fr-par"
}

provider "bunnynet" {
  api_key = var.bunnynet_api_key
}
