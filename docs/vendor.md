# Vendored tiler

The tiler and its OpenTofu module are copied from
[multi-resolution-new-haven](https://github.com/ycgs-lab/multi-resolution-new-haven) at commit
`c063ccfb2c6d87aaa491fb1edc6f8eaa3cc8b770` (release v0.8.2 plus docs).

| Here | There |
|---|---|
| `tiler/` | `tiler/` |
| `terraform/modules/titiler/` | `terraform/tiler/` |
| `scripts/tiler-smoke.sh` | `scripts/aws-tests/tiler-smoke.sh` |

Changes made while copying (the "vendor" commit), so the copy works in this layout:

- `terraform/modules/titiler/deployments.tf`: `app_dir` points at `../../../tiler`.
- `tiler/tests/test_guard_kill.py`: path to `guard/kill.py`.
- `tiler/tests/test_places.py` dropped: it tests the website's place search Lambda, which is not part of the tiler.

Every later change to these files is its own commit in this repository's history (`git log -- tiler terraform/modules/titiler`).
The design documentation for the tiler as vendored stays in the source repository: `docs/tiler/`.

## Changes for the benchmark deployments

See [dev-tiler.md](dev-tiler.md). In short: SnapStart off by default, Cognito JWT instead of the shared
CloudFront secret and CORS allow-list, CloudFront through the shared `cdn` module (Lambda@Edge JWT check,
function URL origins behind OAC). `examples/test` was dropped: it was driven by the source repository's
`scripts/aws-tests/`; the deployments are stacks in ycgs-aws-infra instead.
