# Authentication

Every back-end, direct or behind CloudFront, requires a JWT from one Cognito user pool
(`terraform/modules/auth`, deployed by the `ycgs-tiler/01-shared` stack). There is one user, `test`.

| Path | Who checks the token | How the origin is protected |
|---|---|---|
| Direct (API Gateway) | API Gateway JWT authorizer (issuer = the pool, audience = the app client) | it is the authorizer |
| CloudFront | Lambda@Edge viewer-request function (`terraform/modules/cdn/edge/auth.js.tftpl`): RS256 signature (keys baked in, refreshed on an unknown `kid`), issuer, expiry, client | function URLs with IAM auth / private S3 buckets, reachable only through CloudFront's OAC |
| PMTiles from S3, browser | the identity pool exchanges the ID token for one hour of S3 read credentials; the browser signs range requests | bucket policy: the identity pool role only |
| PMTiles from S3, scripts | your own AWS credentials (aws-sso) | as above |

The edge function drops `Authorization` after checking it, so the cache key is the same for every user and token;
it also answers CORS preflights, and a response headers policy adds CORS headers to every response.

## Setup

```bash
just config         # stack outputs -> .secrets/config.json (reads the state bucket; uses aws-sso)
just set-password   # random password for test -> .secrets/test.env (Cognito admin; uses aws-sso)
just token          # print an access token (cached in .secrets/test.token.json, refreshed when <5 min left)
```

`.secrets/` is gitignored and mode 0700. The password never passes through OpenTofu state. Tokens last
60 minutes; the refresh token 7 days. Benchmarks mint or refresh the token before any timing starts and
again between runs if fewer than five minutes are left (`bench/auth.py`).

Access tokens are used for the APIs (`token_use = access`, client in `client_id`); ID tokens for the identity
pool. Both are accepted by the edge check.
