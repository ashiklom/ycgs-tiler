# `tofu test` (no AWS credentials needed): plans the stack with mocked providers
# and checks the routing and per-region settings derived from datasets.yaml.

mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_resource "aws_cloudfront_distribution" {
    defaults = { arn = "arn:aws:cloudfront::123456789012:distribution/MOCK", id = "MOCK", domain_name = "mock.cloudfront.net" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_cloudwatch_metric_alarm" {
    defaults = { arn = "arn:aws:cloudwatch:us-east-1:123456789012:alarm:mock" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_lambda_function_url" {
    defaults = { function_url = "https://mock.lambda-url.us-east-1.on.aws/" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-west-2:123456789012:secret:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = { api_endpoint = "https://abc123.execute-api.us-east-1.amazonaws.com", execution_arn = "arn:aws:execute-api:us-east-1:123456789012:abc123" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock", qualified_arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:1", version = "1" }
  }
  mock_resource "aws_lambda_alias" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:live", invoke_arn = "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-1:123456789012:function:mock:live/invocations" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "aws" {
  alias = "nasa"

  mock_data "aws_region" {
    defaults = { region = "us-west-2" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_lambda_function_url" {
    defaults = { function_url = "https://mock.lambda-url.us-east-1.on.aws/" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-west-2:123456789012:secret:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = { api_endpoint = "https://abc123.execute-api.us-east-1.amazonaws.com", execution_arn = "arn:aws:execute-api:us-east-1:123456789012:abc123" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock", qualified_arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:1", version = "1" }
  }
  mock_resource "aws_lambda_alias" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:live", invoke_arn = "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-1:123456789012:function:mock:live/invocations" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "aws" {
  alias = "noaa"

  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_lambda_function_url" {
    defaults = { function_url = "https://mock.lambda-url.us-east-1.on.aws/" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-west-2:123456789012:secret:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = { api_endpoint = "https://abc123.execute-api.us-east-1.amazonaws.com", execution_arn = "arn:aws:execute-api:us-east-1:123456789012:abc123" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock", qualified_arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:1", version = "1" }
  }
  mock_resource "aws_lambda_alias" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:live", invoke_arn = "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-1:123456789012:function:mock:live/invocations" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "aws" {
  alias = "ecmwf"

  mock_data "aws_region" {
    defaults = { region = "eu-south-1" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:mock" }
  }
  mock_resource "aws_lambda_function_url" {
    defaults = { function_url = "https://mock.lambda-url.us-east-1.on.aws/" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:us-west-2:123456789012:secret:mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = { api_endpoint = "https://abc123.execute-api.us-east-1.amazonaws.com", execution_arn = "arn:aws:execute-api:us-east-1:123456789012:abc123" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock", qualified_arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:1", version = "1" }
  }
  mock_resource "aws_lambda_alias" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock:live", invoke_arn = "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-1:123456789012:function:mock:live/invocations" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "http" {
  mock_data "http" {
    defaults = { response_body = "{\"keys\":[]}" }
  }
}

variables {
  jwt = { issuer = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_mock", client_id = "mockclient" }
}

override_resource {
  target = terraform_data.image
  values = { output = "testtag" }
}

run "plan" {
  command = plan

  # region routes-assert
  assert {
    condition = module.cdn.routes == {
      "/cmr/*"                        = "nasa"
      "/datasets/nisar-gcov/*"        = "nasa"
      "/datasets/smap-l4/*"           = "nasa"
      "/datasets/hls-l30/*"           = "nasa"
      "/datasets/goes19-abi/*"        = "noaa"
      "/datasets/era5-land-t2m/*"     = "ecmwf"
      "/datasets/viirs-blackmarble/*" = "nasa"
      "/datasets/viirs-lst-daily/*"   = "nasa"
      "/datasets/goes19-lst/*"        = "noaa"
      "/datasets/chirps-daily/*"      = "noaa"
      "/datasets/aster-gdem/*"        = "nasa"
    }
    error_message = "CloudFront routes don't match datasets.yaml"
  }
  # endregion routes-assert

  assert {
    condition     = module.cdn.default_origin == "noaa"
    error_message = "Default origin should be the NOAA (us-east-1) deployment"
  }

  assert {
    condition     = module.nasa.function_name == "ycgs-titiler-nasa" && module.ecmwf.function_name == "ycgs-titiler-ecmwf"
    error_message = "Unexpected function names"
  }

  # region origin-shield-assert
  assert {
    condition = module.cdn.origin_shield_regions == tomap({
      nasa  = "us-west-2"
      noaa  = "us-east-1"
      ecmwf = "eu-central-1" # eu-south-1 has no Origin Shield
    })
    error_message = "Origin Shield should be in (or nearest to) each origin's region"
  }
  # endregion origin-shield-assert

  # region guard-assert
  assert {
    condition     = module.nasa.reserved_concurrency == 60 && module.noaa.reserved_concurrency == 60 && module.ecmwf.reserved_concurrency == 30
    error_message = "Default reserved concurrency should cap the tiler at ~$17/h"
  }

  assert {
    condition = (
      abs(aws_cloudwatch_metric_alarm.kill[0].threshold - 50e9 / 12) < 1
      && aws_cloudwatch_metric_alarm.kill[0].evaluation_periods == 3
      && abs(aws_cloudwatch_metric_alarm.warn["warn-bytes"].threshold - 5e9 / 12) < 1
      && abs(aws_cloudwatch_metric_alarm.warn["warn-requests"].threshold - 50000 / 12) < 1
    )
    error_message = "Guard thresholds: kill at 50 GB/h for 15 min, warn at 5 GB/h or 50,000 requests/h (per 5-minute period)"
  }

  assert {
    condition     = aws_budgets_budget.guard[0].limit_amount == "50" && length(aws_budgets_budget.guard[0].notification) == 1
    error_message = "Budget backstop: $50, and without alert emails only the kill notification"
  }
  # endregion guard-assert

  assert {
    condition     = alltrue([for m in [module.nasa, module.noaa, module.ecmwf] : m.snap_start == "None"])
    error_message = "SnapStart should be off for every deployment by default (benchmark deployments)"
  }
}

run "snap_start_on_for_one_deployment" {
  command = plan
  variables {
    snap_start = { nasa = false, noaa = false, ecmwf = true }
  }
  assert {
    condition     = module.ecmwf.snap_start == "PublishedVersions" && module.nasa.snap_start == "None" && module.noaa.snap_start == "None"
    error_message = "snap_start = true should turn SnapStart on for that deployment only"
  }
}

run "guard_extra_apis" {
  command = plan
  variables {
    guard_extra_functions = [{ name = "places", region = "us-east-1" }]
    guard_extra_apis      = ["api123"]
  }
  assert {
    condition = (
      length(aws_cloudwatch_metric_alarm.api) == 2
      && abs(aws_cloudwatch_metric_alarm.api["kill-api"].threshold - 2000 / 12) < 1
      && aws_cloudwatch_metric_alarm.api["kill-api"].evaluation_periods == 3
      && length(aws_lambda_permission.kill_api_alarm) == 1
    )
    error_message = "Guarded APIs: warn and kill alarms on their request count (kill at 2000/h for 15 min)"
  }
  assert {
    condition     = strcontains(aws_lambda_function.kill[0].environment[0].variables.FUNCTIONS, "\"places\"")
    error_message = "The kill switch must stop the guarded functions too"
  }
}

run "guard_off" {
  command = plan
  variables {
    guard = false
  }
  assert {
    condition     = length(aws_lambda_function.kill) == 0 && length(aws_budgets_budget.guard) == 0
    error_message = "guard = false should create no guard resources"
  }
}

run "origin_shield_off" {
  command = plan
  variables {
    origin_shield = false
  }
  assert {
    condition     = length(module.cdn.origin_shield_regions) == 0
    error_message = "origin_shield = false should leave the origins without Origin Shield"
  }
}

run "jwt_everywhere" {
  command = plan
  assert {
    condition = alltrue([for m in [module.nasa, module.noaa, module.ecmwf] : m.authorizer_issuer == var.jwt.issuer])
    error_message = "Every direct endpoint needs the JWT authorizer"
  }
}

run "ogc_routes_by_dataset_region" {
  command = plan
  variables {
    ogc = true
  }
  assert {
    condition = (
      module.cdn.routes["/xyz/nisar-*"] == "nasa"
      && module.cdn.routes["/collections/viirs-*"] == "nasa"
      && module.cdn.routes["/xyz/era5-*"] == "ecmwf"
      && !contains(keys(module.cdn.routes), "/xyz/landsat-*")
      && length(module.cdn.routes) <= 25
    )
    error_message = "OGC collections must be routed to their dataset's deployment (noaa is the default origin)"
  }
}

run "zip_with_router" {
  command = plan
  variables {
    packaging = "zip"
    router    = true
    ogc       = true
  }
  override_resource {
    target = terraform_data.zip[0]
    values = { output = "/tmp/zips" }
  }
  assert {
    condition = alltrue([for m in [module.nasa, module.noaa, module.ecmwf] :
    m.package_type == "Zip" && m.router_function_name != null])
    error_message = "packaging = zip with router: zip functions and a router in every deployment"
  }
  assert {
    condition     = length(terraform_data.image) == 0
    error_message = "No container images with packaging = zip"
  }
}

run "router_needs_zip" {
  command = plan
  variables {
    router = true
  }
  expect_failures = [var.router]
}
