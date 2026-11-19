"""Cognito tokens for the test user: minted with the password in .secrets/<user>.env,
cached in .secrets/<user>.token.json and refreshed (refresh token) when less than
five minutes are left. No AWS credentials needed (public app client).

    uv run bench/auth.py            # print a valid access token (for curl)
    uv run bench/auth.py --id       # the ID token (identity pool)
    uv run bench/auth.py --s3       # temporary S3 credentials from the identity pool (JSON)
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import boto3
from botocore import UNSIGNED
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ROOT / ".secrets"
MARGIN = 300  # refresh when fewer seconds than this are left


def config() -> dict:
    return json.loads((SECRETS / "config.json").read_text())


def _write_private(path: Path, data: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)


class Tokens:
    def __init__(self, user: str = "test"):
        self.user = user
        self.shared = config()["01-shared"]
        self.cache = SECRETS / f"{user}.token.json"
        self.idp = boto3.client("cognito-idp", region_name=self.shared["region"], config=Config(signature_version=UNSIGNED))
        self._t = json.loads(self.cache.read_text()) if self.cache.exists() else {}

    def _password(self) -> str:
        env = dict(line.split("=", 1) for line in (SECRETS / f"{self.user}.env").read_text().split())
        return env["YCGS_TILER_PASSWORD"]

    def _store(self, result: dict) -> None:
        self._t.update(
            access=result["AccessToken"],
            id=result["IdToken"],
            expires=time.time() + result["ExpiresIn"],
        )
        if "RefreshToken" in result:
            self._t["refresh"] = result["RefreshToken"]
        _write_private(self.cache, self._t)

    def _mint(self) -> None:
        if self._t.get("refresh"):
            try:
                r = self.idp.initiate_auth(
                    ClientId=self.shared["client_id"],
                    AuthFlow="REFRESH_TOKEN_AUTH",
                    AuthParameters={"REFRESH_TOKEN": self._t["refresh"]},
                )
                self._store(r["AuthenticationResult"])
                return
            except self.idp.exceptions.NotAuthorizedException:
                self._t.pop("refresh", None)  # expired or revoked: log in again
        r = self.idp.initiate_auth(
            ClientId=self.shared["client_id"],
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": self.user, "PASSWORD": self._password()},
        )
        self._store(r["AuthenticationResult"])

    def valid_for(self) -> float:
        return self._t.get("expires", 0) - time.time()

    def access(self) -> str:
        if self.valid_for() < MARGIN:
            self._mint()
        return self._t["access"]

    def id(self) -> str:
        if self.valid_for() < MARGIN:
            self._mint()
        return self._t["id"]

    def header(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access()}"}

    def s3_credentials(self) -> dict:
        """Identity pool credentials (the PMTiles read role) for this user."""
        region = self.shared["region"]
        provider = self.shared["jwt"]["issuer"].removeprefix("https://")
        ci = boto3.client("cognito-identity", region_name=region, config=Config(signature_version=UNSIGNED))
        logins = {provider: self.id()}
        identity = ci.get_id(IdentityPoolId=self.shared["identity_pool_id"], Logins=logins)["IdentityId"]
        c = ci.get_credentials_for_identity(IdentityId=identity, Logins=logins)["Credentials"]
        return {
            "AccessKeyId": c["AccessKeyId"],
            "SecretAccessKey": c["SecretKey"],
            "SessionToken": c["SessionToken"],
            "Expiration": c["Expiration"].isoformat(),
        }


if __name__ == "__main__":
    t = Tokens()
    if "--s3" in sys.argv:
        print(json.dumps(t.s3_credentials()))
    else:
        print(t.id() if "--id" in sys.argv else t.access())
