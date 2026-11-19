"""frontend/dev-tokens.json: the test user's tokens for local runs of the front-end (gitignored).

The page loads it only when served from localhost; tokens last an hour (the refresh token a week).
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
from auth import Tokens  # noqa: E402

t = Tokens()
t.access()
out = Path(__file__).resolve().parents[1] / "frontend" / "dev-tokens.json"
fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump({"access": t._t["access"], "id": t._t["id"], "refresh": t._t["refresh"], "expires": t._t["expires"] * 1000}, f)
print(out.relative_to(Path.cwd()) if out.is_relative_to(Path.cwd()) else out)
