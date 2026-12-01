# =======================================================================================
# Konnect: the API gateway's control plane and the trust between it and the local data plane.
# APIs only: LLM and MCP traffic has its own control plane, the AI Gateway (infra/ai-gateway/kong).
# Everything in the act files is created on this control plane; the Kong container on the laptop connects to it as a
# hybrid data plane, receives the configuration and the Enterprise entitlements, and reports analytics back.
# =======================================================================================

resource "konnect_gateway_control_plane" "tripnest" {
  name        = var.control_plane_name
  description = "TripNest demo: the REST APIs and the web app, configured with Terraform (infra/api-gateway/kong)"
  # A hybrid control plane: Konnect stores it as CLUSTER_TYPE_CONTROL_PLANE (CLUSTER_TYPE_HYBRID is accepted on create
  # but read back as CONTROL_PLANE, and any difference here forces Terraform to REPLACE the control plane).
  cluster_type = "CLUSTER_TYPE_CONTROL_PLANE"
  auth_type    = "pinned_client_certs"
  labels       = { project = "tripnest", managed_by = "terraform" }
}

# The data plane proves who it is with this certificate. Only the public part is uploaded; the private key stays in
# infra/secrets and never enters Terraform state.
resource "konnect_gateway_data_plane_client_certificate" "laptop" {
  control_plane_id = konnect_gateway_control_plane.tripnest.id
  title            = "tripnest-laptop"
  cert             = try(file("${path.module}/${var.data_plane_cert_path}"), "")

  lifecycle {
    precondition {
      condition     = can(file("${path.module}/${var.data_plane_cert_path}"))
      error_message = "No data plane certificate at infra/secrets/konnect-dp.crt. Run: make konnect-cert"
    }
  }
}

locals {
  cp_id = konnect_gateway_control_plane.tripnest.id
}
