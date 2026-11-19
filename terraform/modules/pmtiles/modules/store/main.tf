# One region's PMTiles bucket: private, read by CloudFront (OAC), by the
# identity pool's role (browsers signing range requests) and by the hybrid
# dispatcher's Lambda (IAM policies on their side); written by Batch.

terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "name" {
  type = string
}

variable "cloudfront_distribution_arn" {
  type = string
}

data "aws_region" "current" {}

resource "aws_s3_bucket" "this" {
  #checkov:skip=CKV_AWS_18:No access logging (benchmark data)
  #checkov:skip=CKV_AWS_144:No replication: rebuilt from source
  #checkov:skip=CKV_AWS_145:SSE-S3 is sufficient
  #checkov:skip=CKV2_AWS_62:No event notifications
  #checkov:skip=CKV_AWS_21:No versioning: rebuilt from source
  #checkov:skip=CKV2_AWS_61:No lifecycle (benchmark data, deleted with the stack)
  bucket        = "${var.name}-${data.aws_region.current.region}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket                  = aws_s3_bucket.this.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "this" {
  bucket = aws_s3_bucket.this.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Browsers read archives directly with SigV4-signed range requests (identity pool credentials).
resource "aws_s3_bucket_cors_configuration" "this" {
  bucket = aws_s3_bucket.this.id
  cors_rule {
    allowed_methods = ["GET", "HEAD"]
    allowed_origins = ["*"]
    allowed_headers = ["authorization", "range", "if-match", "x-amz-date", "x-amz-security-token", "x-amz-content-sha256", "x-amz-user-agent"]
    expose_headers  = ["etag", "content-range", "content-length", "accept-ranges"]
    max_age_seconds = 7200
  }
}

data "aws_iam_policy_document" "this" {
  statement {
    sid       = "CloudFront"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.this.arn}/*"]
    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [var.cloudfront_distribution_arn]
    }
  }
  statement {
    sid       = "TLSOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.this.arn, "${aws_s3_bucket.this.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "this" {
  bucket     = aws_s3_bucket.this.id
  policy     = data.aws_iam_policy_document.this.json
  depends_on = [aws_s3_bucket_public_access_block.this]
}

output "bucket" {
  value = aws_s3_bucket.this.id
}

output "arn" {
  value = aws_s3_bucket.this.arn
}

output "domain" {
  value = aws_s3_bucket.this.bucket_regional_domain_name
}

output "region" {
  value = data.aws_region.current.region
}
