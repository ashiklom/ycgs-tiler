# One CloudFront distribution in front of the three regional deployments
# (terraform/modules/cdn: JWT checked at the edge, function URLs behind OAC).
# Each dataset preset (/datasets/{id}/*) goes to the deployment named in
# tiler/src/ycgs_titiler/datasets.yaml; /cmr/* goes to the NASA deployment;
# everything else to the NOAA (us-east-1) deployment, which serves the catalog.

# region routes
locals {
  catalog = yamldecode(file("${local.app_dir}/src/ycgs_titiler/datasets.yaml"))

  # Individual outputs, not whole modules: the deployments' permissions need the distribution's ARN.
  cdn_origins = {
    nasa  = { domain = module.nasa.function_url_domain, region = module.nasa.region }
    noaa  = { domain = module.noaa.function_url_domain, region = module.noaa.region }
    ecmwf = { domain = module.ecmwf.function_url_domain, region = module.ecmwf.region }
  }

  # OGC dispatcher: collections are named <dataset>-<product>; datasets
  # rendered outside noaa (the default origin) get routes to their deployment.
  ogc_products = yamldecode(file("${local.app_dir}/src/ycgs_titiler/ogc/products.yaml")).products
  ogc_datasets = var.ogc ? { for id, p in local.ogc_products : p.dataset => p.deployment... if p.deployment != "noaa" } : {}

  routes = concat(
    [{ path = "/cmr/*", origin = "nasa" }],
    [for id, ds in local.catalog.datasets : { path = "/datasets/${id}/*", origin = ds.deployment }],
    flatten([for ds, deps in local.ogc_datasets : [
      { path = "/collections/${ds}-*", origin = deps[0] },
      { path = "/xyz/${ds}-*", origin = deps[0] },
    ]]),
  )
}
# endregion routes

module "cdn" {
  source = "../cdn"

  name = var.name
  jwt  = var.jwt
  origins = {
    for k, o in local.cdn_origins : k => merge(o, { type = "lambda" })
  }
  default_origin = "noaa"
  routes         = local.routes
  price_class    = var.price_class
  origin_shield  = var.origin_shield
  comment        = "${var.name} (multi-region)"
}
