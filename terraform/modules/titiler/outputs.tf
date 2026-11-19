output "url" {
  description = "CloudFront URL (Bearer JWT checked at the edge; cached)"
  value       = module.cdn.url
}

output "distribution_id" {
  value = module.cdn.id
}

output "deployments" {
  description = "Regional deployments: api_endpoint is the direct (uncached) endpoint, Bearer JWT checked by API Gateway"
  value = {
    for k, m in { nasa = module.nasa, noaa = module.noaa, ecmwf = module.ecmwf } : k => {
      region           = m.region
      api_endpoint     = m.api_endpoint
      function_url     = m.function_url
      snap_start       = m.snap_start
      function_name    = m.function_name
      live_version     = m.live_version
      image            = var.packaging == "image" ? "${local.repositories[k]}:${local.image_tag}" : null
      package_type     = m.package_type
      router_function  = m.router_function_name
      lookup_table     = m.lookup_table
      prune_function   = m.prune_function_name
    }
  }
}

output "example_urls" {
  description = "One request per dataset preset"
  value = {
    for id, ds in local.catalog.datasets :
    id => "${module.cdn.url}/datasets/${id}/${keys(ds.renders)[0]}/WebMercatorQuad/tilejson.json"
  }
}

output "cors_origins" {
  description = "Origins allowed in CORS on the direct endpoints."
  value       = var.cors_origins
}

output "edge_auth_function" {
  value = module.cdn.edge_auth_function
}

output "guard" {
  description = "Cost guard: alert topic, kill switch function (us-east-1) and budget"
  value = var.guard ? {
    alert_topic   = aws_sns_topic.alerts[0].arn
    kill_function = aws_lambda_function.kill[0].function_name
    budget        = try(aws_budgets_budget.guard[0].name, null)
  } : null
}
