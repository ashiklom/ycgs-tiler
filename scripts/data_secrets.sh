# Source this to export the tiler's data credentials as ephemeral OpenTofu
# variables (never printed or stored in state): the Earthdata login from
# ~/.netrc (urs.earthdata.nasa.gov) and the CDS API key from
# $YCGS_CREDENTIALS_TOML (default: multi-resolution-new-haven's _credentials.toml).
eval "$(python3 - <<'PY'
import os, shlex, tomllib
from pathlib import Path
out = {}
rc = Path.home() / ".netrc"
words = rc.read_text().split() if rc.exists() else []
for i, w in enumerate(words[:-1]):
    if w == "machine" and words[i + 1] == "urs.earthdata.nasa.gov":
        rest = words[i + 2 :]
        rest = rest[: rest.index("machine")] if "machine" in rest else rest
        entry = dict(zip(rest[::2], rest[1::2]))
        out["TF_VAR_earthdata_username"] = entry.get("login", "")
        out["TF_VAR_earthdata_password"] = entry.get("password", "")
creds = Path(os.environ.get("YCGS_CREDENTIALS_TOML", Path.home() / "projects/yale/multi-resolution-new-haven/_credentials.toml"))
if creds.exists() and (key := tomllib.loads(creds.read_text()).get("cds_api_key")):
    out["TF_VAR_cds_api_key"] = key
for k, v in out.items():
    print(f"export {k}={shlex.quote(v)}")
PY
)"
[ -n "${TF_VAR_earthdata_username:-}" ] || echo "warning: no urs.earthdata.nasa.gov login in ~/.netrc" >&2
[ -n "${TF_VAR_cds_api_key:-}" ] || echo "warning: no cds_api_key found" >&2
