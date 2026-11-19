# Back-end 3: static PMTiles. One private bucket per region (each product's
# archives go to the region of the deployment that serves it, so the hybrid
# dispatcher reads them in-region), one CloudFront distribution in front of
# all three (OAC; JWT checked at the edge; /<dataset>-*/ routed to its
# region), read access for the identity pool's role (browsers sign their own
# range requests), and AWS Batch on Fargate in each region to build them next
# to the data (python -m ycgs_titiler.pmtiles_build).
#
# Providers as in the titiler module: aws (us-east-1: CloudFront, Lambda@Edge),
# aws.nasa, aws.noaa, aws.ecmwf. Needs docker (buildx) and the AWS CLI.

terraform {
  required_version = ">= 1.8"
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      version               = "~> 6.0"
      configuration_aliases = [aws.nasa, aws.noaa, aws.ecmwf]
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
    http = {
      source  = "hashicorp/http"
      version = "~> 3.4"
    }
  }
}

variable "name" {
  type    = string
  default = "ycgs-tiler-pmtiles"
}

variable "jwt" {
  type = object({ issuer = string, client_id = string })
}

variable "reader_role_name" {
  type        = string
  description = "Identity pool role of signed-in users (auth module): gets read access to the buckets"
}

variable "secret_arns" {
  type        = map(list(string))
  description = "Per deployment (nasa, noaa, ecmwf): data credential secrets the build jobs load (Earthdata, CDS)"
  default     = {}
}

variable "image_platform" {
  type    = string
  default = "linux/arm64"
}

variable "price_class" {
  type    = string
  default = "PriceClass_100"
}

variable "batch_max_vcpus" {
  type        = number
  description = "Per region: vCPUs running at once (cost guard; Fargate ARM ~$0.04 per vCPU-hour with 4 GB/vCPU)"
  default     = 32
}

locals {
  app_dir = "${path.module}/../../../tiler"
  app_files = sort([
    for f in setunion(fileset(local.app_dir, "src/**"), ["pyproject.toml", "uv.lock", "Dockerfile"]) :
    f if !strcontains(f, "__pycache__")
  ])
  image_tag = "batch-${substr(sha256(join("\n", [for f in local.app_files : "${f} ${filesha256("${local.app_dir}/${f}")}"])), 0, 16)}"

  products = yamldecode(file("${local.app_dir}/src/ycgs_titiler/ogc/products.yaml")).products
  datasets = { for id, p in local.products : p.dataset => p.deployment... if p.deployment != "noaa" }
}

# region stores
module "store_nasa" {
  source                      = "./modules/store"
  providers                   = { aws = aws.nasa }
  name                        = var.name
  cloudfront_distribution_arn = module.cdn.arn
}

module "store_noaa" {
  source                      = "./modules/store"
  providers                   = { aws = aws.noaa }
  name                        = var.name
  cloudfront_distribution_arn = module.cdn.arn
}

module "store_ecmwf" {
  source                      = "./modules/store"
  providers                   = { aws = aws.ecmwf }
  name                        = var.name
  cloudfront_distribution_arn = module.cdn.arn
}

locals {
  bucket_arns = [module.store_nasa.arn, module.store_noaa.arn, module.store_ecmwf.arn]
  # Where `pmtiles_build --upload auto` puts each product: its deployment's bucket.
  buckets_env = { YCGS_PMTILES_BUCKETS = jsonencode({
    nasa = module.store_nasa.bucket, noaa = module.store_noaa.bucket, ecmwf = module.store_ecmwf.bucket
  }) }
}

resource "aws_iam_role_policy" "reader" {
  name = "${var.name}-read"
  role = var.reader_role_name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject"]
      Resource = [for b in local.bucket_arns : "${b}/*"]
    }]
  })
}
# endregion stores

module "cdn" {
  source = "../cdn"
  name   = var.name
  jwt    = var.jwt
  origins = {
    nasa  = { domain = module.store_nasa.domain, type = "s3", region = module.store_nasa.region }
    noaa  = { domain = module.store_noaa.domain, type = "s3", region = module.store_noaa.region }
    ecmwf = { domain = module.store_ecmwf.domain, type = "s3", region = module.store_ecmwf.region }
  }
  default_origin = "noaa"
  routes         = [for ds, deps in local.datasets : { path = "/${ds}-*", origin = deps[0] }]
  price_class    = var.price_class
  comment        = "${var.name} (static PMTiles, three regions)"
}

# region batch
module "ecr_nasa" {
  source    = "../titiler/modules/ecr"
  providers = { aws = aws.nasa }
  name      = "${var.name}-nasa"
}

module "ecr_noaa" {
  source    = "../titiler/modules/ecr"
  providers = { aws = aws.noaa }
  name      = "${var.name}-noaa"
}

module "ecr_ecmwf" {
  source    = "../titiler/modules/ecr"
  providers = { aws = aws.ecmwf }
  name      = "${var.name}-ecmwf"
}

locals {
  repositories = {
    nasa  = module.ecr_nasa.repository_url
    noaa  = module.ecr_noaa.repository_url
    ecmwf = module.ecr_ecmwf.repository_url
  }
}

resource "terraform_data" "image" {
  for_each         = local.repositories
  input            = local.image_tag
  triggers_replace = [local.image_tag, each.value, var.image_platform]

  provisioner "local-exec" {
    working_dir = local.app_dir
    interpreter = ["bash", "-c"]
    environment = {
      REPO     = each.value
      TAG      = local.image_tag
      PLATFORM = var.image_platform
    }
    command = <<-EOT
      set -euo pipefail
      registry="$${REPO%%/*}"
      region="$(cut -d. -f4 <<<"$registry")"
      if aws ecr describe-images --region "$region" --repository-name "$${REPO#*/}" --image-ids imageTag="$TAG" >/dev/null 2>&1; then
        echo "$REPO:$TAG already pushed"; exit 0
      fi
      aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$registry"
      docker buildx build --platform "$PLATFORM" --target batch --provenance=false --sbom=false --push -t "$REPO:$TAG" .
    EOT
  }
}

module "batch_nasa" {
  source            = "./modules/batch"
  providers         = { aws = aws.nasa }
  name              = "${var.name}-nasa"
  image_uri         = "${local.repositories.nasa}:${terraform_data.image["nasa"].output}"
  write_bucket_arns = local.bucket_arns
  secret_arns       = lookup(var.secret_arns, "nasa", [])
  max_vcpus         = var.batch_max_vcpus
  environment = merge(local.buckets_env, {
    YCGS_FEATURES                          = "cmr,ogc"
    TITILER_CMR_EARTHDATA_S3_DIRECT_ACCESS = "TRUE"
  })
}

module "batch_noaa" {
  source            = "./modules/batch"
  providers         = { aws = aws.noaa }
  name              = "${var.name}-noaa"
  image_uri         = "${local.repositories.noaa}:${terraform_data.image["noaa"].output}"
  write_bucket_arns = local.bucket_arns
  secret_arns       = lookup(var.secret_arns, "noaa", [])
  max_vcpus         = var.batch_max_vcpus
  environment       = merge(local.buckets_env, { YCGS_FEATURES = "ogc" })
}

module "batch_ecmwf" {
  source            = "./modules/batch"
  providers         = { aws = aws.ecmwf }
  name              = "${var.name}-ecmwf"
  image_uri         = "${local.repositories.ecmwf}:${terraform_data.image["ecmwf"].output}"
  write_bucket_arns = local.bucket_arns
  secret_arns       = lookup(var.secret_arns, "ecmwf", [])
  max_vcpus         = var.batch_max_vcpus
  environment       = merge(local.buckets_env, { YCGS_FEATURES = "ogc" })
}
# endregion batch

output "url" {
  description = "CloudFront URL: /<product>/<time>.<format>.pmtiles (Bearer JWT)"
  value       = module.cdn.url
}

output "distribution_id" {
  value = module.cdn.id
}

output "buckets" {
  description = "Per deployment: bucket and region (archives of a product go to its deployment's bucket)"
  value = {
    nasa  = { bucket = module.store_nasa.bucket, region = module.store_nasa.region }
    noaa  = { bucket = module.store_noaa.bucket, region = module.store_noaa.region }
    ecmwf = { bucket = module.store_ecmwf.bucket, region = module.store_ecmwf.region }
  }
}

output "batch" {
  description = "Per deployment: Batch job queue and definition (submit with `just pmtiles-submit`)"
  value = {
    for k, m in { nasa = module.batch_nasa, noaa = module.batch_noaa, ecmwf = module.batch_ecmwf } :
    k => { region = m.region, job_queue = m.job_queue, job_definition = m.job_definition, log_group = m.log_group }
  }
}
