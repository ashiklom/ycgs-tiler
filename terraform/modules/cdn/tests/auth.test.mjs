// The Lambda@Edge JWT check (edge/auth.js.tftpl), rendered as OpenTofu would and run on fake requests:
//   node --test terraform/modules/cdn/tests/
import assert from "node:assert/strict";
import { generateKeyPairSync, sign } from "node:crypto";
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const ISSUER = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test";
const CLIENT = "client123";

const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const other = generateKeyPairSync("rsa", { modulusLength: 2048 });
const jwk = { ...publicKey.export({ format: "jwk" }), kid: "k1", alg: "RS256", use: "sig" };

// templatefile(): ${jsonencode(x)} and ${jwks}
const src = readFileSync(join(here, "../edge/auth.js.tftpl"), "utf8")
  .replace("${jsonencode(issuer)}", JSON.stringify(ISSUER))
  .replace("${jsonencode(client_id)}", JSON.stringify(CLIENT))
  .replace("${jwks}", JSON.stringify({ keys: [jwk] }));
const dir = mkdtempSync(join(tmpdir(), "edge-auth-"));
writeFileSync(join(dir, "index.js"), src);
const { handler } = createRequire(import.meta.url)(join(dir, "index.js"));

const b64 = (o) => Buffer.from(typeof o === "string" ? o : JSON.stringify(o)).toString("base64url");
function jwt(claims, { key = privateKey, kid = "k1", alg = "RS256" } = {}) {
  const head = b64({ alg, kid, typ: "JWT" });
  const body = b64({ iss: ISSUER, token_use: "access", client_id: CLIENT, exp: Date.now() / 1000 + 600, ...claims });
  return `${head}.${body}.${sign("RSA-SHA256", Buffer.from(`${head}.${body}`), key).toString("base64url")}`;
}
const event = (headers = {}, method = "GET") => ({
  Records: [{ cf: { request: { method, uri: "/xyz/a/1/2/3.png", headers: { host: [{ key: "Host", value: "d1.cloudfront.net" }], ...headers } } } }],
});
const bearer = (t) => ({ authorization: [{ key: "Authorization", value: `Bearer ${t}` }] });

test("a valid access token passes, without Authorization and with the viewer host", async () => {
  const r = await handler(event(bearer(jwt({}))));
  assert.equal(r.status, undefined);
  assert.equal(r.headers.authorization, undefined);
  assert.equal(r.headers["x-ycgs-host"][0].value, "d1.cloudfront.net");
});

test("a valid ID token passes (client in aud)", async () => {
  const r = await handler(event(bearer(jwt({ token_use: "id", client_id: undefined, aud: CLIENT }))));
  assert.equal(r.status, undefined);
});

for (const [name, token, detail] of [
  ["no token", null, "missing bearer token"],
  ["expired", jwt({ exp: Date.now() / 1000 - 1 }), "expired"],
  ["other issuer", jwt({ iss: "https://evil.example" }), "wrong issuer"],
  ["other client", jwt({ client_id: "nope" }), "wrong client"],
  ["other key", jwt({}, { key: other.privateKey }), "bad signature"],
  ["unknown kid", jwt({}, { kid: "k9" }), "unknown signing key"],
  ["alg none", `${b64({ alg: "none", kid: "k1" })}.${b64({ iss: ISSUER })}.`, "unexpected algorithm"],
  ["garbage", "abc", "malformed token"],
]) {
  test(`rejected: ${name}`, async () => {
    const r = await handler(event(token ? bearer(token) : {}));
    assert.equal(r.status, "401");
    assert.equal(JSON.parse(r.body).detail, detail);
    assert.equal(r.headers["access-control-allow-origin"][0].value, "*");
  });
}

test("CORS preflight is answered at the edge without a token", async () => {
  const r = await handler(event({}, "OPTIONS"));
  assert.equal(r.status, "204");
  assert.match(r.headers["access-control-allow-headers"][0].value, /authorization/);
});
