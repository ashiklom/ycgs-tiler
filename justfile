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

# Tests: tiler (pytest), the edge JWT check (node), the OpenTofu module plans
test:
  cd tiler && uv run pytest -q
  node --test terraform/modules/cdn/tests/auth.test.mjs
  cd terraform/modules/titiler && tofu init -backend=false -input=false >/dev/null && tofu test

# frontend/products.json and frontend/config.json (after `just config`)
frontend-data:
  cd tiler && uv run python ../scripts/frontend_data.py

# frontend/dev-tokens.json: sign the local front-end in as the test user (localhost only)
dev-tokens:
  uv run scripts/dev_tokens.py

# Serve the front-end at http://localhost:8090/ (signed in with `just dev-tokens`)
serve: frontend-data dev-tokens
  caddy file-server --root frontend --listen localhost:8090

# Rebuild frontend/vendor/pmtiles-aws4fetch.js from frontend/vendor-src/package.json
vendor:
  cd frontend/vendor-src && npm ci && npm run build

# PMTiles on AWS Batch: `just pmtiles sample`, `just pmtiles wait`, `just pmtiles index` (see scripts/pmtiles_submit.py)
pmtiles *args:
  cd tiler && {{aws}} uv run python ../scripts/pmtiles_submit.py {{args}}

# Build PMTiles locally: `just pmtiles-local sample --products chirps-precip --out-dir ../pmtiles/out/sample`
pmtiles-local *args:
  cd tiler && uv run python -m ycgs_titiler.pmtiles_build {{args}}
