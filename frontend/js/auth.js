// Cognito sign-in for the test user, from the browser (USER_PASSWORD_AUTH on
// the public app client), token refresh, and identity pool credentials for
// reading PMTiles straight from S3. Tokens live in sessionStorage; the
// password is never stored. Benchmarks inject tokens with setTokens().

const KEY = "ycgs-tiler-tokens";
let cfg = null;

export function configure(cognito) {
  cfg = cognito;
}

async function idp(target, body) {
  const r = await fetch(`https://cognito-idp.${cfg.region}.amazonaws.com/`, {
    method: "POST",
    headers: { "Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": `AWSCognitoIdentityProviderService.${target}` },
    body: JSON.stringify(body),
  });
  const j = await r.json();
  if (!r.ok) throw new Error(j.message || j.__type || `Cognito ${r.status}`);
  return j;
}

function store(res, refresh) {
  const t = {
    access: res.AccessToken,
    id: res.IdToken,
    refresh: res.RefreshToken || refresh,
    expires: Date.now() + res.ExpiresIn * 1000,
  };
  sessionStorage.setItem(KEY, JSON.stringify(t));
  creds = null;
  return t;
}

export function tokens() {
  const t = sessionStorage.getItem(KEY);
  return t ? JSON.parse(t) : null;
}

export function setTokens(t) {
  sessionStorage.setItem(KEY, JSON.stringify(t));
  creds = null;
}

export function signedIn() {
  return !!tokens();
}

export async function signIn(username, password) {
  const r = await idp("InitiateAuth", { AuthFlow: "USER_PASSWORD_AUTH", ClientId: cfg.client_id, AuthParameters: { USERNAME: username, PASSWORD: password } });
  return store(r.AuthenticationResult);
}

export function signOut() {
  sessionStorage.removeItem(KEY);
  creds = null;
}

let refreshing = null;
/** A valid token set (refreshed when less than five minutes are left). */
export async function valid() {
  const t = tokens();
  if (!t) throw new Error("not signed in");
  if (t.expires - Date.now() > 5 * 60 * 1000) return t;
  refreshing ??= idp("InitiateAuth", { AuthFlow: "REFRESH_TOKEN_AUTH", ClientId: cfg.client_id, AuthParameters: { REFRESH_TOKEN: t.refresh } })
    .then((r) => store(r.AuthenticationResult, t.refresh))
    .finally(() => (refreshing = null));
  return refreshing;
}

/** Synchronous header for tile requests (call valid() before a burst of requests). */
export function authHeader() {
  const t = tokens();
  return t ? { Authorization: `Bearer ${t.access}` } : {};
}

let creds = null;
/** Temporary AWS credentials from the identity pool (S3 read of the PMTiles buckets). */
export async function awsCredentials() {
  if (creds && creds.expires - Date.now() > 5 * 60 * 1000) return creds;
  const t = await valid();
  const provider = `cognito-idp.${cfg.region}.amazonaws.com/${cfg.user_pool_id}`;
  const call = async (target, body) => {
    const r = await fetch(`https://cognito-identity.${cfg.region}.amazonaws.com/`, {
      method: "POST",
      headers: { "Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": `AWSCognitoIdentityService.${target}` },
      body: JSON.stringify(body),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.message || `Cognito identity ${r.status}`);
    return j;
  };
  const { IdentityId } = await call("GetId", { IdentityPoolId: cfg.identity_pool_id, Logins: { [provider]: t.id } });
  const { Credentials: c } = await call("GetCredentialsForIdentity", { IdentityId, Logins: { [provider]: t.id } });
  creds = { accessKeyId: c.AccessKeyId, secretAccessKey: c.SecretKey, sessionToken: c.SessionToken, expires: c.Expiration * 1000 };
  return creds;
}
