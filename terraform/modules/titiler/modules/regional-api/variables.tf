variable "name" {
  type        = string
  description = "Resource name prefix, e.g. ycgs-titiler-nasa"
}

variable "image_uri" {
  type        = string
  description = "Container image (repository:tag) in this region's ECR repository"
}

variable "architecture" {
  type        = string
  description = "Lambda architecture, matching the image platform"
  default     = "arm64"
  validation {
    condition     = contains(["arm64", "x86_64"], var.architecture)
    error_message = "architecture must be arm64 or x86_64."
  }
}

variable "memory_size" {
  type        = number
  description = "Lambda memory (MB); CPU scales with it"
  default     = 3008
}

variable "timeout" {
  type        = number
  description = "Lambda timeout (s); API Gateway HTTP APIs stop waiting after 30 s"
  default     = 30
}

variable "reserved_concurrency" {
  type        = number
  description = "Cap on concurrent executions (cost guard); null = unreserved"
  default     = null
}

variable "snap_start" {
  type        = bool
  description = "Lambda SnapStart on published versions"
  default     = false
}

variable "jwt" {
  type        = object({ issuer = string, client_id = string })
  description = "Cognito issuer and app client: the API Gateway route requires one of its tokens"
}

variable "cors_origins" {
  type        = list(string)
  description = "Origins allowed by API Gateway's CORS configuration"
  default     = ["*"]
}

variable "cloudfront" {
  type        = bool
  description = "Let a CloudFront distribution (cloudfront_distribution_arn) call the function URL"
  default     = true
}

variable "cloudfront_distribution_arn" {
  type        = string
  description = "Distribution allowed to call the function URL (through OAC)"
  default     = null
}

variable "keep_versions" {
  type        = number
  description = "Published versions to keep, the live one included (each SnapStart version is billed for its cached snapshot). With 1, rolling back means redeploying an earlier ref"
  default     = 1
}

variable "environment" {
  type        = map(string)
  description = "Extra Lambda environment variables"
  default     = {}
}

variable "secret_arns" {
  type        = list(string)
  description = "Secrets Manager secrets the function reads at init (JSON key/values become env vars)"
  default     = []
}

variable "throttling_rate_limit" {
  type        = number
  description = "API Gateway steady-state requests per second"
  default     = 100
}

variable "throttling_burst_limit" {
  type        = number
  description = "API Gateway burst"
  default     = 200
}

variable "log_retention_days" {
  type    = number
  default = 14
}

variable "lookup_cache" {
  type        = bool
  description = "Persistent cache of slow lookups (CMR granule searches, GOES listings): a DynamoDB table and a weekly prune job"
  default     = false
}

variable "lookup_prune_schedule" {
  type        = string
  description = "EventBridge Scheduler expression of the lookup cache's prune job (UTC)"
  default     = "cron(0 7 ? * MON *)"
}

variable "read_buckets" {
  type        = list(string)
  description = "S3 buckets the function may read (hybrid dispatcher: PMTiles)"
  default     = []
}

# region packaging-variables
variable "package_type" {
  type        = string
  description = "Image (container image_uri) or Zip (managed python3.14 runtime; zip_dir/zip_tag)"
  default     = "Image"
  validation {
    condition     = contains(["Image", "Zip"], var.package_type)
    error_message = "package_type must be Image or Zip."
  }
}

variable "zip_dir" {
  type        = string
  description = "Local directory with tiler.zip (and router.zip): the tiler image's `zip` build target"
  default     = null
}

variable "zip_tag" {
  type        = string
  description = "Content hash of the zips (part of their S3 keys: a new tag deploys new code)"
  default     = null
}

variable "router" {
  type        = bool
  description = "Put the router Lambda (router.zip: OGC metadata, outside providers, PMTiles) in front: API Gateway, the function URL and CloudFront call it, and it invokes the tiler for the rest. Needs package_type Zip"
  default     = false
}

variable "router_memory_size" {
  type    = number
  default = 1024
}

variable "ephemeral_storage_mb" {
  type        = number
  description = "Zip packages unpack their dependencies to /tmp (about 350 MB)"
  default     = 1024
}
# endregion packaging-variables
