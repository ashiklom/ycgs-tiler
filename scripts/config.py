"""Collect the outputs of the ycgs-tiler-bench stacks (ycgs-aws-infra, stacks/ycgs-tiler/*)
into .secrets/config.json, the one file the benchmarks, helpers and front-end read.

Reads the OpenTofu state objects straight from the state bucket, so it needs AWS
credentials that can read it (aws-sso exec -p AWSPartnerYCGS:AdministratorAccess).
"""

import json
import os
from pathlib import Path

import boto3

BUCKET = "ycgs-use1-terraform"
PREFIX = "ycgs/ycgs-tiler/"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".secrets" / "config.json"


def main() -> None:
    s3 = boto3.client("s3", region_name="us-east-1")
    stacks = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PREFIX):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            name = key[len(PREFIX):]
            if "/" in name:  # e.g. workspaces
                continue
            state = json.loads(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())
            stacks[name] = {k: v["value"] for k, v in state.get("outputs", {}).items()}
    if "01-shared" not in stacks:
        raise SystemExit(f"no ycgs-tiler-bench stacks under s3://{BUCKET}/{PREFIX}")
    OUT.parent.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(OUT, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(stacks, f, indent=2, sort_keys=True)
    print(f"{OUT.relative_to(ROOT)}: {', '.join(sorted(stacks))}")


if __name__ == "__main__":
    main()
