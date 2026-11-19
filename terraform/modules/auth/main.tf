# Who may use the tilers: a Cognito user pool whose JWTs every deployment
# checks (API Gateway JWT authorizers on the direct endpoints, Lambda@Edge on
# CloudFront), and an identity pool that turns the same login into short-lived
# S3 read credentials for static PMTiles (no server in between).
#
# Users are created without a password (it would sit in state): set one with
# `just set-password <user>` in ycgs-tiler, which keeps it in .secrets/ only.

terraform {
  required_version = ">= 1.8"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "name" {
  type        = string
  description = "Resource name prefix"
}

variable "users" {
  type        = set(string)
  description = "Users (passwords are set outside tofu)"
  default     = ["test"]
}

variable "token_minutes" {
  type        = number
  description = "Access / ID token lifetime (minutes)"
  default     = 60
}

variable "refresh_token_days" {
  type    = number
  default = 7
}

data "aws_region" "current" {}

resource "aws_cognito_user_pool" "this" {
  name                = var.name
  user_pool_tier      = "LITE"
  deletion_protection = "INACTIVE" # test pool: tear down freely
  mfa_configuration   = "OFF"

  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  # Random passwords from `just set-password`.
  password_policy {
    minimum_length                   = 32
    require_lowercase                = false
    require_uppercase                = false
    require_numbers                  = false
    require_symbols                  = false
    temporary_password_validity_days = 1
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "admin_only"
      priority = 1
    }
  }
}

# One public client (no secret) for scripts, benchmarks and the browser.
resource "aws_cognito_user_pool_client" "this" {
  name         = "${var.name}-client"
  user_pool_id = aws_cognito_user_pool.this.id

  generate_secret               = false
  explicit_auth_flows           = ["ALLOW_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true

  access_token_validity  = var.token_minutes
  id_token_validity      = var.token_minutes
  refresh_token_validity = var.refresh_token_days
  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
}

resource "aws_cognito_user" "this" {
  for_each       = var.users
  user_pool_id   = aws_cognito_user_pool.this.id
  username       = each.key
  message_action = "SUPPRESS"
  enabled        = true
  lifecycle {
    ignore_changes = [enabled] # `just set-password` enables it
  }
}

# region identity-pool
resource "aws_cognito_identity_pool" "this" {
  identity_pool_name               = replace(var.name, "-", "_")
  allow_unauthenticated_identities = false
  allow_classic_flow               = false

  cognito_identity_providers {
    client_id               = aws_cognito_user_pool_client.this.id
    provider_name           = aws_cognito_user_pool.this.endpoint
    server_side_token_check = true
  }
}

data "aws_iam_policy_document" "authenticated_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity", "sts:TagSession"]
    principals {
      type        = "Federated"
      identifiers = ["cognito-identity.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "cognito-identity.amazonaws.com:aud"
      values   = [aws_cognito_identity_pool.this.id]
    }
    condition {
      test     = "ForAnyValue:StringLike"
      variable = "cognito-identity.amazonaws.com:amr"
      values   = ["authenticated"]
    }
  }
}

# No permissions here: stacks that own data (PMTiles buckets) attach read policies to it.
resource "aws_iam_role" "authenticated" {
  name               = "${var.name}-authenticated"
  assume_role_policy = data.aws_iam_policy_document.authenticated_assume.json
}

resource "aws_cognito_identity_pool_roles_attachment" "this" {
  identity_pool_id = aws_cognito_identity_pool.this.id
  roles = {
    authenticated = aws_iam_role.authenticated.arn
  }
}
# endregion identity-pool

output "user_pool_id" {
  value = aws_cognito_user_pool.this.id
}

output "client_id" {
  value = aws_cognito_user_pool_client.this.id
}

output "region" {
  value = data.aws_region.current.region
}

output "issuer" {
  description = "JWT issuer (iss claim)"
  value       = "https://${aws_cognito_user_pool.this.endpoint}"
}

output "jwt" {
  description = "Pass to the tiler modules' jwt variable"
  value = {
    issuer    = "https://${aws_cognito_user_pool.this.endpoint}"
    client_id = aws_cognito_user_pool_client.this.id
  }
}

output "identity_pool_id" {
  value = aws_cognito_identity_pool.this.id
}

output "authenticated_role_name" {
  description = "Role the identity pool gives signed-in users; attach data read policies to it"
  value       = aws_iam_role.authenticated.name
}

output "users" {
  value = sort(tolist(var.users))
}
