terraform {
  required_version = ">= 1.9"

  required_providers {
    # Official provider for self-hosted Kong Gateway (talks to the Admin API).
    kong-gateway = {
      source  = "Kong/kong-gateway"
      version = "~> 1.4.1"
    }
  }
}

provider "kong-gateway" {
  server_url  = var.kong_admin_url
  admin_token = var.kong_admin_token
}
