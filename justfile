aws := "aws-sso exec -p AWSPartnerYCGS:AdministratorAccess --"

# List recipes
default:
  @just --list

# Collect the ycgs-tiler-bench stack outputs into .secrets/config.json (reads the state bucket)
config:
  {{aws}} uv run scripts/config.py

# Give the Cognito user a new random password, kept in .secrets/<user>.env only
set-password user="test":
  {{aws}} uv run scripts/set_password.py {{user}}

# Print a valid access token for the test user (cached, refreshed as needed)
token:
  @uv run bench/auth.py

# Tiler unit tests
test:
  cd tiler && uv run pytest -q
