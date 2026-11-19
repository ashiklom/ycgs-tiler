"""Give a Cognito user (default: test) a new random password, kept only in
.secrets/<user>.env (mode 0600, gitignored). Needs admin AWS credentials.

    aws-sso exec -p AWSPartnerYCGS:AdministratorAccess -- just set-password
"""

import json
import os
import secrets
import sys
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]


def main(user: str = "test") -> None:
    shared = json.loads((ROOT / ".secrets" / "config.json").read_text())["01-shared"]
    idp = boto3.client("cognito-idp", region_name=shared["region"])
    password = secrets.token_urlsafe(30)
    idp.admin_set_user_password(UserPoolId=shared["user_pool_id"], Username=user, Password=password, Permanent=True)
    idp.admin_enable_user(UserPoolId=shared["user_pool_id"], Username=user)
    path = ROOT / ".secrets" / f"{user}.env"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"YCGS_TILER_USERNAME={user}\nYCGS_TILER_PASSWORD={password}\n")
    (ROOT / ".secrets" / f"{user}.token.json").unlink(missing_ok=True)
    print(f"password for {user} set; stored in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
