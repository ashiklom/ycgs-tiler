# Monthly budget over everything tagged with one cost-allocation tag value
# (e.g. Name = ycgs-tiler-bench across all the benchmark stacks): email at
# 50% and 80% spent and at a 100% forecast. Billing data lags by hours.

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
  type = string
}

variable "limit_usd" {
  type    = number
  default = 50
}

variable "tag" {
  type        = object({ key = string, value = string })
  description = "Activated cost-allocation tag the budget counts"
}

variable "emails" {
  type = list(string)
}

resource "aws_budgets_budget" "this" {
  name         = "${var.name}-budget"
  budget_type  = "COST"
  limit_amount = tostring(var.limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = [format("user:%s$%s", var.tag.key, var.tag.value)]
  }

  dynamic "notification" {
    for_each = { a50 = ["ACTUAL", 50], a80 = ["ACTUAL", 80], f100 = ["FORECASTED", 100] }
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value[1]
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value[0]
      subscriber_email_addresses = var.emails
    }
  }
}

output "name" {
  value = aws_budgets_budget.this.name
}
