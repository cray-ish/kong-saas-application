output "act" {
  description = "The act this gateway configuration represents."
  value       = var.act
}

output "endpoints" {
  description = "What the gateway exposes in this act."
  value = merge(
    {
      web      = "${var.public_url}/"
      flights  = "${var.public_url}/api/flights"
      airports = "${var.public_url}/api/airports"
      hotels   = "${var.public_url}/api/hotels"
      bookings = "${var.public_url}/api/bookings"
    },
    local.on.identity ? {
      login      = "${local.issuer_public}/account"
      developers = "${var.public_url}/developers"
    } : {},
  )
}

output "plugins_enabled" {
  description = "Kong plugins active in this act (for the run sheet)."
  value = sort(distinct(compact(concat(
    ["prometheus", "opentelemetry"],
    local.on.traffic ? ["bot-detection", "rate-limiting-advanced", "proxy-cache-advanced", "canary"] : [],
    local.on.identity ? ["request-transformer", "openid-connect", "acl", "oas-validation"] : [],
    local.on.billing ? ["metering-and-billing"] : [],
    local.on.billing && local.billing.entitlements.enabled ? ["entitlement-enforcement"] : [],
  ))))
}

output "konnect_control_plane_id" {
  description = "Control plane ID in Konnect (open it at cloud.konghq.com to see the configuration and analytics)."
  value       = local.cp_id
}

output "data_plane_env" {
  description = "Settings the local Kong data plane needs to connect (make kong-up writes them to infra/secrets)."
  value = {
    KONG_CLUSTER_CONTROL_PLANE         = "${trimprefix(konnect_gateway_control_plane.tripnest.config.control_plane_endpoint, "https://")}:443"
    KONG_CLUSTER_SERVER_NAME           = trimprefix(konnect_gateway_control_plane.tripnest.config.control_plane_endpoint, "https://")
    KONG_CLUSTER_TELEMETRY_ENDPOINT    = "${trimprefix(konnect_gateway_control_plane.tripnest.config.telemetry_endpoint, "https://")}:443"
    KONG_CLUSTER_TELEMETRY_SERVER_NAME = trimprefix(konnect_gateway_control_plane.tripnest.config.telemetry_endpoint, "https://")
  }
}
