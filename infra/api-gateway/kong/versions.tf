terraform {
  required_version = ">= 1.9"

  required_providers {
    # Kong Konnect: the control plane in the cloud. Every gateway entity below is created there, and the local Kong
    # data plane (infra/api-gateway/compose.yml) pulls its configuration from it.
    konnect = {
      source  = "Kong/konnect"
      version = "~> 3.28.0"
    }
  }
}

provider "konnect" {
  server_url            = "https://${var.konnect_region}.api.konghq.com"
  personal_access_token = var.konnect_token
}
