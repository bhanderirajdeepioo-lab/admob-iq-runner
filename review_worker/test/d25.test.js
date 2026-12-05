// D25 (plan §8, 5 Dec): ＋ Add partner takes a name — the Worker gives the page the domain partner addresses are attached in
// (zoneOf: the owner host's own domain). Synthetic only. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupPartner } from "./harness.js";

test("[C-U8] GET tenants carries the owner host's domain (where a partner address is attached); none when the only owner host is localhost", async () => {
  const t = await setupPartner();
  const r = await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner });
  assert.equal(r.status, 200);
  assert.equal(r.json.zone, "example.test");
  const l = await setupPartner({ env: { OWNER_HOSTS: "localhost" } });
  const s = await l.call("GET", "/api/admin/tenants", { token: l.tokens.owner });
  assert.equal(s.status, 200);
  assert.equal(s.json.zone, null);
});
