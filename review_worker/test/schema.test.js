// D1 schema: idempotent creation, versioning, constraints, partial unique indexes, schema.sql == db.js. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { FakeD1 } from "./fake_d1.js";
import {
  SCHEMA, SCHEMA_VERSION, MIGRATIONS, CONFIG_LOG_DDL, MARKS_DDL, RANGES_DDL, LV_LOG_DDL, TENANT_DDL, CONNECT_GMAIL_DDL, RUNS_DDL, TENANT_APPS_DDL, TENANT_ACCESS_DDL, CONNECT_PENDING_DDL, TEAM_DDL, TEAM_LOGIN_DDL, ensureSchema,
  splitSql, addDays,
  _resetSchemaForTests, STORE_DDL, storeDb, ensureStore,
} from "../src/db.js";
import { readdirSync } from "node:fs";

const TABLES = ["rv_actions", "rv_flags", "rv_meta", "rv_notes", "rv_snoozes", "rv_state"];
const hasConfigLog = (db) => db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE type = 'table' AND name = 'config_log'")[0].n === 1;
const hasMarks = (db) => db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE name IN ('cmp_marks', 'cmp_marks_one_live', 'cmp_marks_log')")[0].n === 3;
const hasLvLog = (db) => db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE type = 'table' AND name = 'lv_log'")[0].n === 1;
const hasRanges = (db) => db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE name IN ('cmp_ranges', 'cmp_ranges_one_live', 'cmp_ranges_log')")[0].n === 3;
const INDEXES = ["rv_actions_day", "rv_flags_day", "rv_flags_one_open", "rv_flags_status", "rv_notes_day", "rv_snoozes_one_live"];

const objects = (db, type) => db.q("SELECT name FROM sqlite_master WHERE type = ? AND name LIKE 'rv_%' ORDER BY name", type).map((r) => r.name);
const NEW7 = /EXISTS (tenants|users|user_tenants|section_off|audit_log|tenant_accounts|connections) /;
const hasConnections = (db) => db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE type = 'table' AND name = 'connections'")[0].n === 1;
const throwsConstraint = (fn) => assert.throws(fn, /constraint/i);

test("schema.sql equals the DDL in db.js (SCHEMA)", () => {
  const file = readFileSync(fileURLToPath(new URL("../schema.sql", import.meta.url)), "utf8");
  assert.equal(file.trim(), SCHEMA.trim());
});

test("splitSql: 28 statements; a ';' inside a trailing comment does not split", () => {
  const parts = splitSql(SCHEMA);
  assert.equal(parts.length, 28);
  assert.ok(parts.some((p) => p.includes("append-only; never UPDATE/DELETE")));
  for (const p of parts) assert.match(p, /^(CREATE|INSERT)/);
});

test("ensureSchema creates every table + index, schema_version = 13, and is idempotent", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  assert.equal(await ensureSchema(db), 13);
  assert.equal(SCHEMA_VERSION, 13);
  assert.ok(hasLvLog(db));
  assert.deepEqual(objects(db, "table"), TABLES);
  assert.ok(hasConfigLog(db));
  assert.ok(hasMarks(db));
  assert.ok(hasRanges(db));
  assert.deepEqual(objects(db, "index"), INDEXES);
  const batches = db.batches;
  await ensureSchema(db);
  assert.equal(db.batches, batches, "second call in the same isolate does nothing");
  _resetSchemaForTests();                          // a new isolate on the same database
  db.sqlite.exec("INSERT INTO rv_state (day, app, st, who, at) VALUES ('2026-10-01','a1a1a1a1a1a1','ok','x@example.test','t')");
  assert.equal(await ensureSchema(db), 13);
  assert.deepEqual(objects(db, "table"), TABLES);
  assert.deepEqual(db.q("SELECT k, v FROM rv_meta"), [{ k: "schema_version", v: "13" }]);
  assert.equal(db.q("SELECT COUNT(*) AS n FROM rv_state")[0].n, 1, "existing data kept");
});

test("ensureSchema: a failure is not cached (next call retries); separate databases each get the schema", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  db.failNext = new Error("temporary");
  await assert.rejects(ensureSchema(db), /temporary/);
  assert.equal(await ensureSchema(db), 13);
  const other = new FakeD1();
  assert.equal(await ensureSchema(other), 13);
  assert.deepEqual(objects(other, "table"), TABLES);
});

test("MIGRATIONS run in order in one batch each and bump schema_version", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  const [f1, f2] = [SCHEMA_VERSION + 1, SCHEMA_VERSION + 2];   // two future migrations (never a real one: D35 T2 added 13)
  MIGRATIONS[f1] = ["ALTER TABLE rv_notes ADD COLUMN edited_at TEXT"];
  MIGRATIONS[f2] = ["CREATE INDEX IF NOT EXISTS rv_notes_who ON rv_notes(who)"];
  try {
    assert.equal(await ensureSchema(db), f2);
    assert.deepEqual(db.q("SELECT v FROM rv_meta WHERE k = 'schema_version'"), [{ v: String(f2) }]);
    assert.ok(db.q("PRAGMA table_info(rv_notes)").some((c) => c.name === "edited_at"));
    _resetSchemaForTests();
    assert.equal(await ensureSchema(db), f2, "already migrated → nothing re-run");
  } finally {
    delete MIGRATIONS[f1];
    delete MIGRATIONS[f2];
    _resetSchemaForTests();
  }
});

// The first released DDL (schema_version 1): rv_flags without dec_day / done_day.
const V1_FLAGS = `CREATE TABLE IF NOT EXISTS rv_flags (
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, app TEXT NOT NULL, app_label TEXT NOT NULL DEFAULT '',
  feature TEXT, note TEXT NOT NULL DEFAULT '', raised_by TEXT NOT NULL, raised_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','kaam','closed','withdrawn')),
  decision TEXT CHECK (decision IN ('theek','kaam','band')), dec_note TEXT, dec_by TEXT, dec_at TEXT,
  done_note TEXT, done_by TEXT, done_at TEXT, wd_by TEXT, wd_at TEXT)`;

test("a schema_version 1 database is migrated to 13 (rv_flags gets dec_day / done_day, config_log, the marks + compare tables, lv_log; data kept); a new one reaches 13", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  db.sqlite.exec("CREATE TABLE rv_meta (k TEXT PRIMARY KEY, v TEXT NOT NULL); INSERT INTO rv_meta VALUES ('schema_version', '1');");
  db.sqlite.exec(V1_FLAGS);
  db.sqlite.exec("INSERT INTO rv_flags (day, app, raised_by, raised_at) VALUES ('2026-10-01', 'a1a1a1a1a1a1', 'x@example.test', 't')");
  assert.equal(await ensureSchema(db), 13);
  const cols = db.q("PRAGMA table_info(rv_flags)").map((c) => c.name);
  assert.ok(cols.includes("dec_day") && cols.includes("done_day"));
  assert.ok(hasConfigLog(db));
  assert.ok(hasMarks(db));
  assert.ok(hasRanges(db));
  assert.deepEqual(db.q("SELECT v FROM rv_meta WHERE k = 'schema_version'"), [{ v: "13" }]);
  assert.equal(db.q("SELECT COUNT(*) AS n FROM rv_flags")[0].n, 1, "existing flag kept");
  assert.ok(hasConnections(db));
  _resetSchemaForTests();
  assert.equal(await ensureSchema(db), 13, "migrated once; a new isolate does not re-run it");
  _resetSchemaForTests();
  const fresh = new FakeD1();
  assert.equal(await ensureSchema(fresh), 13);
  assert.ok(fresh.q("PRAGMA table_info(rv_flags)").some((c) => c.name === "dec_day"));
  assert.ok(hasConfigLog(fresh));
  assert.ok(hasMarks(fresh));
  assert.ok(hasRanges(fresh));
  _resetSchemaForTests();
});

test("a schema_version 2 database is migrated to 13: config_log, the marks and the compare tables, lv_log added, review data untouched", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  const v2 = splitSql(SCHEMA).filter((s) => !s.includes("config_log") && !s.includes("cmp_marks") && !s.includes("cmp_ranges") && !s.includes("lv_log") && !NEW7.test(s) && !s.startsWith("INSERT"));
  for (const s of v2) db.sqlite.exec(s);
  db.sqlite.exec("INSERT INTO rv_meta VALUES ('schema_version', '2')");
  db.sqlite.exec("INSERT INTO rv_state (day, app, st, who, at) VALUES ('2026-10-01','a1a1a1a1a1a1','ok','x@example.test','t')");
  assert.equal(hasConfigLog(db), false);
  const batches = db.batches;
  assert.equal(await ensureSchema(db), 13);
  assert.equal(db.batches, batches + 12, "the schema batch + one batch per migration (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)");
  assert.ok(hasLvLog(db));
  assert.ok(hasConfigLog(db));
  assert.ok(hasMarks(db));
  assert.ok(hasRanges(db));
  assert.deepEqual(db.q("SELECT v FROM rv_meta WHERE k = 'schema_version'"), [{ v: "13" }]);
  assert.equal(db.q("SELECT COUNT(*) AS n FROM rv_state")[0].n, 1, "existing review state kept");
  assert.ok(hasConnections(db));
  const cols = db.q("PRAGMA table_info(config_log)").map((c) => c.name);
  assert.deepEqual(cols, ["id", "who", "at", "file", "bytes", "result", "commit_sha"]);
  _resetSchemaForTests();
});

test("MIGRATIONS[3] creates the same config_log table as SCHEMA", () => {
  const norm = (s) => s.replace(/--[^\n]*/g, "").replace(/\s+/g, " ").trim();
  const inSchema = splitSql(SCHEMA).find((s) => s.includes("config_log"));
  assert.deepEqual(MIGRATIONS[3], [CONFIG_LOG_DDL]);
  assert.equal(norm(inSchema), norm(CONFIG_LOG_DDL));
});

test("MIGRATIONS[4] creates the same marks table, index and log as SCHEMA", () => {
  const norm = (s) => s.replace(/--[^\n]*/g, "").replace(/\s+/g, " ").trim();
  const inSchema = splitSql(SCHEMA).filter((s) => s.includes("cmp_marks"));
  assert.deepEqual(MIGRATIONS[4], MARKS_DDL);
  assert.deepEqual(inSchema.map(norm), MARKS_DDL.map(norm));
});

test("MIGRATIONS[5] creates the same compare table, index and log as SCHEMA — new tables only (IF NOT EXISTS), no ALTER", () => {
  const norm = (s) => s.replace(/--[^\n]*/g, "").replace(/\s+/g, " ").trim();
  const inSchema = splitSql(SCHEMA).filter((s) => s.includes("cmp_ranges"));
  assert.deepEqual(MIGRATIONS[5], RANGES_DDL);
  assert.deepEqual(inSchema.map(norm), RANGES_DDL.map(norm));
  for (const s of RANGES_DDL) assert.match(s, /^CREATE (UNIQUE INDEX|TABLE) IF NOT EXISTS /);
});

test("cmp_ranges_one_live: one LIVE compare per app + both ranges + name; a deleted one does not count", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  await ensureSchema(db);
  const ins = (name, del = null) => db.sqlite.prepare(
    "INSERT INTO cmp_ranges (app, b_from, b_to, a_from, a_to, name, who, at, deleted_at) VALUES ('*', '2026-08-01', '2026-08-07', '2026-09-01', '2026-09-07', ?, 'x@example.test', 't', ?)")
    .run(name, del);
  ins("Diwali");
  throwsConstraint(() => ins("Diwali"));
  ins("Diwali", "2026-10-01T00:00:00.000Z");       // deleted rows do not count
  ins("Holi");
  throwsConstraint(() => db.sqlite.exec("INSERT INTO cmp_ranges_log (at, who, act, cmp, app, b_from, b_to, a_from, a_to, name) VALUES ('t','x','edit',1,'*','a','b','c','d','n')"));
});

test("rv_flags_one_open: one OPEN flag per app + feature (NULL = poori app is its own slot); closed ones do not count", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  await ensureSchema(db);
  const ins = (app, feature, status = "open") => db.sqlite.prepare(
    "INSERT INTO rv_flags (day, app, feature, raised_by, raised_at, status) VALUES ('2026-10-01', ?, ?, 'x@example.test', 't', ?)")
    .run(app, feature, status);
  ins("a1a1a1a1a1a1", null);
  throwsConstraint(() => ins("a1a1a1a1a1a1", null));
  ins("a1a1a1a1a1a1", "kamai");
  throwsConstraint(() => ins("a1a1a1a1a1a1", "kamai"));
  ins("b2b2b2b2b2b2", "kamai");                    // other app
  ins("a1a1a1a1a1a1", "kamai", "closed");          // history rows are unlimited
  ins("a1a1a1a1a1a1", "kamai", "kaam");
  ins("a1a1a1a1a1a1", "kamai", "withdrawn");
  db.sqlite.exec("UPDATE rv_flags SET status = 'closed' WHERE app = 'a1a1a1a1a1a1' AND feature = 'kamai' AND status = 'open'");
  ins("a1a1a1a1a1a1", "kamai");                    // re-flag after a decision
  throwsConstraint(() => ins("a1a1a1a1a1a1", "kamai", "maybe"));
  throwsConstraint(() => db.sqlite.exec("UPDATE rv_flags SET decision = 'later' WHERE id = 1"));
});

test("rv_snoozes_one_live: one uncleared snooze per app + feature; days must be 7 or 14", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  await ensureSchema(db);
  const ins = (feature, days = 7, cleared = null) => db.sqlite.prepare(
    "INSERT INTO rv_snoozes (app, feature, day, until, days, who, at, cleared_at) VALUES ('a1a1a1a1a1a1', ?, '2026-10-01', '2026-10-08', ?, 'x@example.test', 't', ?)")
    .run(feature, days, cleared);
  ins("ads");
  throwsConstraint(() => ins("ads"));
  ins("ads", 14, "2026-10-02T00:00:00.000Z");      // cleared rows do not count
  ins("kamai", 14);
  throwsConstraint(() => ins("setup", 10));
});

test("rv_state: st must be ok / kal / flag; (day, app) is the primary key", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  await ensureSchema(db);
  const ins = (st) => db.sqlite.prepare("INSERT INTO rv_state (day, app, st, who, at) VALUES ('2026-10-01', 'a1a1a1a1a1a1', ?, 'x', 't')").run(st);
  throwsConstraint(() => ins("done"));
  ins("ok");
  throwsConstraint(() => ins("kal"));
  assert.equal(db.q("SELECT snz FROM rv_state")[0].snz, "[]");
});

test("the fake D1 behaves like D1 where the Worker relies on it", async () => {
  const db = new FakeD1();
  await db.exec("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT UNIQUE)");
  assert.throws(() => db.prepare("SELECT 1").bind(undefined), /D1_TYPE_ERROR/);
  assert.throws(() => db.prepare("SELECT 1").bind({}), /D1_TYPE_ERROR/);
  const r = await db.prepare("INSERT INTO t (v) VALUES (?)").bind("a").run();
  assert.equal(r.success, true);
  assert.deepEqual([r.meta.changes, r.meta.last_row_id], [1, 1]);
  assert.equal(await db.prepare("SELECT v FROM t WHERE id = ?").bind(1).first("v"), "a");
  assert.equal(await db.prepare("SELECT v FROM t WHERE id = ?").bind(9).first(), null);
  await assert.rejects(db.prepare("SELECT v FROM t").first("nope"), /D1_COLUMN_NOTFOUND/);
  assert.deepEqual((await db.prepare("SELECT id, v FROM t").all()).results, [{ id: 1, v: "a" }]);
  assert.deepEqual(await db.prepare("SELECT id, v FROM t").raw({ columnNames: true }), [["id", "v"], [1, "a"]]);
  await assert.rejects(db.batch([
    db.prepare("INSERT INTO t (v) VALUES ('b')"),
    db.prepare("INSERT INTO t (v) VALUES ('a')"),       // UNIQUE violation → whole batch rolled back
  ]), /UNIQUE constraint failed/);
  assert.equal(db.q("SELECT COUNT(*) AS n FROM t")[0].n, 1);
  const res = await db.batch([db.prepare("INSERT INTO t (v) VALUES ('c')"), db.prepare("SELECT COUNT(*) AS n FROM t")]);
  assert.equal(res[0].meta.changes, 1);
  assert.deepEqual(res[1].results, [{ n: 2 }]);
  assert.equal((await db.prepare("SELECT ? AS b").bind(true).first("b")), 1);
});

test("addDays: calendar arithmetic across month / year ends", () => {
  assert.equal(addDays("2026-10-02", 7), "2026-10-09");
  assert.equal(addDays("2026-12-28", 14), "2027-01-11");
  assert.equal(addDays("2028-02-22", 7), "2028-02-29");
});

test("a schema_version 5 database is migrated to 13: lv_log added (the level-action audit), everything else untouched", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  const v5 = splitSql(SCHEMA).filter((s) => !s.includes("lv_log") && !NEW7.test(s) && !s.startsWith("INSERT"));
  for (const s of v5) db.sqlite.exec(s);
  db.sqlite.exec("INSERT INTO rv_meta VALUES ('schema_version', '5')");
  db.sqlite.exec("INSERT INTO config_log (who, at, file, bytes, result) VALUES ('x@example.test', 't', 'app_names', 2, 'ok')");
  assert.equal(hasLvLog(db), false);
  assert.equal(await ensureSchema(db), 13);
  assert.ok(hasLvLog(db));
  assert.deepEqual(db.q("PRAGMA table_info(lv_log)").map((c) => c.name),
    ["id", "at", "who", "act", "app", "fam", "action_id", "result", "commit_sha"]);
  assert.equal(db.q("SELECT COUNT(*) AS n FROM config_log")[0].n, 1, "existing audit rows kept");
  assert.ok(hasConnections(db));
  assert.deepEqual(MIGRATIONS[6], [LV_LOG_DDL]);
  assert.ok(SCHEMA.includes(LV_LOG_DDL.replace("CREATE TABLE IF NOT EXISTS lv_log (", "").split("\n")[1].trim()));
  _resetSchemaForTests();
});

test("a schema_version 6 database is migrated to 13: the 6 tenant tables, connections and tenant_access added, old rows kept", async () => {
  _resetSchemaForTests();
  const db = new FakeD1();
  for (const s of splitSql(SCHEMA).filter((s) => !NEW7.test(s) && !s.startsWith("INSERT"))) db.sqlite.exec(s);
  db.sqlite.exec("INSERT INTO rv_meta VALUES ('schema_version', '6')");
  db.sqlite.exec("INSERT INTO lv_log (at, who, act, result) VALUES ('t', 'x@example.test', 'a', 'ok')");
  assert.equal(await ensureSchema(db), 13);
  for (const n of ["tenants", "users", "user_tenants", "section_off", "audit_log", "tenant_accounts", "connections", "tenant_access"]) {
    assert.equal(db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE type = 'table' AND name = ?", n)[0].n, 1, n);
  }
  assert.equal(db.q("SELECT COUNT(*) AS n FROM lv_log")[0].n, 1, "existing rows kept");
  assert.deepEqual(db.q("SELECT v FROM rv_meta WHERE k = 'schema_version'"), [{ v: "13" }]);
  assert.deepEqual(MIGRATIONS[7], TENANT_DDL);
  _resetSchemaForTests();
});

test("MIGRATIONS[7] creates the same connections table as SCHEMA (Phase 2: the refresh token only as ciphertext)", () => {
  const norm = (s) => s.replace(/--[^\n]*/g, "").replace(/\s+/g, " ").trim();
  const inSchema = splitSql(SCHEMA).filter((s) => s.includes("EXISTS connections "));
  const inDdl = TENANT_DDL.filter((s) => s.includes("EXISTS connections "));
  assert.equal(inSchema.length, 1);
  assert.equal(inDdl.length, 1);
  assert.equal(norm(inSchema[0]), norm(inDdl[0]));
  assert.doesNotMatch(inDdl[0], /--/);
  assert.equal(SCHEMA_VERSION, 13, "migration 7 is live: D17's Gmail columns are migration 8, D19's tenant_access migration 9, D28's pending 10, D35's team tables 11, D35b's team login 12, D35 T2's lines 13");
});

test("[C-P7][C-P9][C-P10] MIGRATIONS[8] (D17) adds google_sub + google_email to connections (ALTER only), the partner_runs and tenant_apps tables; a live version 7 database keeps its rows; a new one gets the same", async () => {
  assert.deepEqual(MIGRATIONS[8], [...CONNECT_GMAIL_DDL, RUNS_DDL, TENANT_APPS_DDL]);
  assert.deepEqual(CONNECT_GMAIL_DDL, ["ALTER TABLE connections ADD COLUMN google_sub TEXT", "ALTER TABLE connections ADD COLUMN google_email TEXT"]);
  assert.match(RUNS_DDL, /^CREATE TABLE IF NOT EXISTS partner_runs \(/);
  assert.match(TENANT_APPS_DDL, /^CREATE TABLE IF NOT EXISTS tenant_apps \(/);
  assert.equal(SCHEMA.includes("google_") || SCHEMA.includes("partner_runs") || SCHEMA.includes("tenant_apps"), false, "SCHEMA stays at version 7: every database gets these through migration 8");
  const cols = (db) => db.q("PRAGMA table_info(connections)").map((c) => c.name);
  _resetSchemaForTests();
  const v7 = new FakeD1();
  for (const s of splitSql(SCHEMA)) v7.sqlite.exec(s);   // a live version 7 database (SCHEMA ends with its version row)
  v7.sqlite.exec("INSERT INTO connections (id, tenant_id, products, skipped, granted, enc_token, iv, owner_made, created_at, consent_by, consent_at) "
    + "VALUES ('cn_x', 'beta', '[\"admob\"]', '[]', '', 'e', 'i', 0, 't', 'x@example.test', 't')");
  const before = v7.q("SELECT * FROM connections");
  const batches = v7.batches;
  assert.equal(await ensureSchema(v7), 13);
  assert.equal(v7.batches, batches + 7, "the schema batch + migrations 8, 9, 10, 11, 12 and 13");
  assert.deepEqual(cols(v7).slice(-3), ["google_sub", "google_email", "pending"]);
  assert.deepEqual(v7.q("SELECT * FROM connections"), before.map((r) => ({ ...r, google_sub: null, google_email: null, pending: 0 })), "row kept, no Gmail yet, confirmed (D28)");
  assert.deepEqual(v7.q("PRAGMA table_info(partner_runs)").map((c) => c.name), ["tenant_id", "run", "started_at", "state", "step", "updated_at"]);
  assert.deepEqual(v7.q("PRAGMA table_info(tenant_apps)").map((c) => c.name), ["tenant_id", "app_id", "account_id", "name", "state", "found_at", "ticked_by", "ticked_at"]);
  _resetSchemaForTests();
  assert.equal(await ensureSchema(v7), 13, "a new isolate does not run the ALTER again");
  _resetSchemaForTests();
  const fresh = new FakeD1();
  assert.equal(await ensureSchema(fresh), 13);
  assert.deepEqual(cols(fresh), cols(v7));
  for (const n of ["partner_runs", "tenant_apps"]) assert.equal(fresh.q("SELECT sql FROM sqlite_master WHERE name = ?", n)[0].sql, v7.q("SELECT sql FROM sqlite_master WHERE name = ?", n)[0].sql);
  _resetSchemaForTests();
});

test("[C-P11] MIGRATIONS[9] (D19) adds the tenant_access table (each partner host's own Access app); a live version 8 database keeps its rows; a new one gets the same", async () => {
  assert.deepEqual(MIGRATIONS[9], [TENANT_ACCESS_DDL]);
  assert.match(TENANT_ACCESS_DDL, /^CREATE TABLE IF NOT EXISTS tenant_access \(/);
  assert.equal(SCHEMA.includes("tenant_access"), false, "SCHEMA stays at version 7: every database gets it through migration 9");
  _resetSchemaForTests();
  const v8 = new FakeD1();
  for (const s of [...splitSql(SCHEMA), ...MIGRATIONS[8]]) v8.sqlite.exec(s);   // a live version 8 database
  v8.sqlite.exec("UPDATE rv_meta SET v = '8' WHERE k = 'schema_version'");
  v8.sqlite.exec("INSERT INTO tenants (id, name, host, created_at) VALUES ('beta', 'Beta Demo', 'beta.example.test', 't')");
  _resetSchemaForTests();
  const batches = v8.batches;
  assert.equal(await ensureSchema(v8), 13);
  assert.equal(v8.batches, batches + 6, "the schema batch + migrations 9, 10, 11, 12 and 13");
  assert.deepEqual(v8.q("PRAGMA table_info(tenant_access)").map((c) => c.name), ["tenant_id", "host", "app_id", "policy_id", "aud", "made_at", "synced_at", "sync_error"]);
  assert.deepEqual(v8.q("SELECT id FROM tenants"), [{ id: "beta" }], "rows kept");
  _resetSchemaForTests();
  const fresh = new FakeD1();
  assert.equal(await ensureSchema(fresh), 13);
  assert.equal(fresh.q("SELECT sql FROM sqlite_master WHERE name = 'tenant_access'")[0].sql, v8.q("SELECT sql FROM sqlite_master WHERE name = 'tenant_access'")[0].sql);
  _resetSchemaForTests();
});

test("[C-U11] MIGRATIONS[10] (D28) adds connections.pending (ALTER only, DEFAULT 0): a live version 9 database keeps its lines, all confirmed; a new one gets the same", async () => {
  assert.deepEqual(MIGRATIONS[10], [CONNECT_PENDING_DDL]);
  assert.equal(CONNECT_PENDING_DDL, "ALTER TABLE connections ADD COLUMN pending INTEGER NOT NULL DEFAULT 0 CHECK (pending IN (0,1))");
  assert.equal(SCHEMA.includes("pending"), false, "SCHEMA stays at version 7: every database gets it through migration 10");
  _resetSchemaForTests();
  const v9 = new FakeD1();
  for (const s of [...splitSql(SCHEMA), ...MIGRATIONS[8], ...MIGRATIONS[9]]) v9.sqlite.exec(s);   // a live version 9 database
  v9.sqlite.exec("UPDATE rv_meta SET v = '9' WHERE k = 'schema_version'");
  v9.sqlite.exec("INSERT INTO connections (id, tenant_id, products, skipped, granted, enc_token, iv, owner_made, created_at, consent_by, consent_at) "
    + "VALUES ('cn_x', 'beta', '[\"admob\"]', '[]', '', 'e', 'i', 0, 't', 'x@example.test', 't')");
  const before = v9.q("SELECT * FROM connections");
  const batches = v9.batches;
  assert.equal(await ensureSchema(v9), 13);
  assert.equal(v9.batches, batches + 5, "the schema batch + migrations 10, 11, 12 and 13");
  assert.deepEqual(v9.q("SELECT * FROM connections"), before.map((r) => ({ ...r, pending: 0 })), "every line made before D28 is confirmed");
  assert.throws(() => v9.sqlite.exec("UPDATE connections SET pending = 2"), /CHECK constraint/);
  _resetSchemaForTests();
  assert.equal(await ensureSchema(v9), 13, "a new isolate does not run the ALTER again");
  _resetSchemaForTests();
  const fresh = new FakeD1();
  assert.equal(await ensureSchema(fresh), 13);
  assert.equal(fresh.q("SELECT sql FROM sqlite_master WHERE name = 'connections'")[0].sql, v9.q("SELECT sql FROM sqlite_master WHERE name = 'connections'")[0].sql);
  _resetSchemaForTests();
});

test("MIGRATIONS[11] (D35) adds tm_people, tm_access and the tm_holder index (new objects only): a live version 10 database keeps its rows, a new one gets the same; email lower case, money / disabled 0|1, mode review|view, one review holder per app-feature", async () => {
  assert.deepEqual(MIGRATIONS[11], TEAM_DDL);
  for (const s of TEAM_DDL) assert.match(s, /^CREATE (UNIQUE INDEX|TABLE) IF NOT EXISTS tm_/);
  assert.equal(SCHEMA.includes("tm_"), false, "SCHEMA stays at version 7: every database gets them through migration 11");
  _resetSchemaForTests();
  const v10 = new FakeD1();
  for (const s of [...splitSql(SCHEMA), ...MIGRATIONS[8], ...MIGRATIONS[9], ...MIGRATIONS[10]]) v10.sqlite.exec(s);   // a live version 10 database
  v10.sqlite.exec("UPDATE rv_meta SET v = '10' WHERE k = 'schema_version'");
  v10.sqlite.exec("INSERT INTO users (email, role, created_at, created_by) VALUES ('s@example.test', 'staff', 't', 'o@example.test')");
  const batches = v10.batches;
  assert.equal(await ensureSchema(v10), 13);
  assert.equal(v10.batches, batches + 4, "the schema batch + migrations 11, 12 and 13");
  assert.deepEqual(v10.q("PRAGMA table_info(tm_people)").map((c) => c.name), ["email", "name", "senior", "money", "disabled", "created_at", "created_by", "pass_hash", "office_free"]);
  assert.deepEqual(v10.q("PRAGMA table_info(tm_access)").map((c) => c.name), ["email", "app_key", "feat", "mode", "name", "acct", "icon", "set_by", "set_at"]);
  assert.deepEqual(v10.q("SELECT email FROM users"), [{ email: "s@example.test" }], "rows kept");
  const person = (email, money = 0, disabled = 0) => v10.sqlite.prepare(
    "INSERT INTO tm_people (email, name, money, disabled, created_at, created_by) VALUES (?, 'P', ?, ?, 't', 'o@example.test')").run(email, money, disabled);
  throwsConstraint(() => person("Upper@example.test"));
  throwsConstraint(() => person("m@example.test", 2));
  throwsConstraint(() => person("d@example.test", 0, 2));
  person("a@example.test");
  person("b@example.test");
  throwsConstraint(() => person("a@example.test"));
  const grant = (email, mode, feat = "firstopen", key = "a1a1a1a1a1a1") => v10.sqlite.prepare(
    "INSERT INTO tm_access (email, app_key, feat, mode, set_by, set_at) VALUES (?, ?, ?, ?, 'o@example.test', 't')").run(email, key, feat, mode);
  grant("a@example.test", "review");
  throwsConstraint(() => grant("b@example.test", "review"));   // tm_holder: one review holder per app-feature
  grant("b@example.test", "view");                             // views are not limited
  grant("b@example.test", "review", "other");                  // another feature is its own slot
  throwsConstraint(() => grant("a@example.test", "view"));     // PRIMARY KEY (email, app_key, feat)
  throwsConstraint(() => grant("a@example.test", "edit", "firstopen", "b2b2b2b2b2b2"));
  _resetSchemaForTests();
  assert.equal(await ensureSchema(v10), 13, "a new isolate does not run it again");
  _resetSchemaForTests();
  const fresh = new FakeD1();
  assert.equal(await ensureSchema(fresh), 13);
  for (const n of ["tm_people", "tm_access", "tm_holder"]) {
    assert.equal(fresh.q("SELECT sql FROM sqlite_master WHERE name = ?", n)[0].sql, v10.q("SELECT sql FROM sqlite_master WHERE name = ?", n)[0].sql, n);
  }
  _resetSchemaForTests();
});

test("MIGRATIONS[12] (D35b) adds the team's password login (tm_people.pass_hash + office_free; tm_sessions, tm_fail, tm_office_net, tm_office_block): a live version 11 database keeps its people and rows, a new one gets the same; office_free 0/1 only", async () => {
  assert.deepEqual(MIGRATIONS[12], TEAM_LOGIN_DDL);
  for (const s of TEAM_LOGIN_DDL) assert.match(s, /^(ALTER TABLE tm_people ADD COLUMN|CREATE (INDEX|TABLE) IF NOT EXISTS tm_)/);
  _resetSchemaForTests();
  const v11 = new FakeD1();
  for (const s of [...splitSql(SCHEMA), ...MIGRATIONS[8], ...MIGRATIONS[9], ...MIGRATIONS[10], ...MIGRATIONS[11]]) v11.sqlite.exec(s);   // a live version 11 database
  v11.sqlite.exec("UPDATE rv_meta SET v = '11' WHERE k = 'schema_version'");
  v11.sqlite.exec("INSERT INTO tm_people (email, name, money, disabled, created_at, created_by) VALUES ('asha', 'P', 0, 0, 't', 'o@example.test')");
  v11.sqlite.exec("INSERT INTO tm_access (email, app_key, feat, mode, set_by, set_at) VALUES ('asha', 'a1a1a1a1a1a1', 'firstopen', 'view', 'o@example.test', 't')");
  const batches = v11.batches;
  assert.equal(await ensureSchema(v11), 13);
  assert.equal(v11.batches, batches + 3, "the schema batch + migrations 12 and 13");
  assert.deepEqual(v11.q("SELECT email, pass_hash, office_free FROM tm_people"), [{ email: "asha", pass_hash: null, office_free: 0 }], "rows kept; no password yet");
  assert.deepEqual(v11.q("SELECT count(*) AS n FROM tm_access"), [{ n: 1 }]);
  const cols = (n) => v11.q(`PRAGMA table_info(${n})`).map((c) => c.name);
  assert.deepEqual([cols("tm_sessions"), cols("tm_fail"), cols("tm_office_net"), cols("tm_office_block")], [
    ["token_hash", "email", "created_at", "expires_at", "renewed_at"], ["k", "n", "first_at", "until"],
    ["net", "label", "org", "added_at", "added_by"], ["net", "who", "first_at", "last_at", "n", "org"]]);
  throwsConstraint(() => v11.sqlite.exec("UPDATE tm_people SET office_free = 2"));
  throwsConstraint(() => v11.sqlite.exec("INSERT INTO tm_office_block (net, who, first_at, last_at, n) VALUES ('192.0.2.4', 'a', 't', 't', 1), ('192.0.2.4', 'a', 't', 't', 1)"));
  _resetSchemaForTests();
  assert.equal(await ensureSchema(v11), 13, "a new isolate does not run it again");
  _resetSchemaForTests();
  const fresh = new FakeD1();
  assert.equal(await ensureSchema(fresh), 13);
  for (const n of ["tm_people", "tm_sessions", "tm_sessions_email", "tm_fail", "tm_office_net", "tm_office_block"]) {
    assert.equal(fresh.q("SELECT sql FROM sqlite_master WHERE name = ?", n)[0].sql, v11.q("SELECT sql FROM sqlite_master WHERE name = ?", n)[0].sql, n);
  }
  _resetSchemaForTests();
});

// ── Δ2: a partner's store = named copies of the rv_ / cmp_ tables ──────────────────────────────

test("[C-L2] a partner store is its own copy of the rv_/cmp_ tables", async () => {
  const STORE_TABLES = ["cmp_marks", "cmp_marks_log", "cmp_ranges", "cmp_ranges_log", "rv_actions", "rv_flags", "rv_notes", "rv_snoozes", "rv_state"];
  const STORE_INDEXES = ["cmp_marks_one_live", "cmp_ranges_one_live", "rv_actions_day", "rv_flags_day", "rv_flags_one_open", "rv_flags_status", "rv_notes_day", "rv_snoozes_one_live"];
  assert.equal(STORE_DDL.length, 17);
  _resetSchemaForTests();
  const db = new FakeD1();
  const beta = () => db.q("SELECT type, name FROM sqlite_master WHERE name LIKE 't\\_beta\\_\\_%' ESCAPE '\\' ORDER BY name");
  const master = () => db.q("SELECT type, name, sql FROM sqlite_master ORDER BY name");
  await ensureStore(db, "beta");
  assert.deepEqual(beta().filter((r) => r.type === "table").map((r) => r.name), STORE_TABLES.map((n) => "t_beta__" + n));
  assert.deepEqual(beta().filter((r) => r.type === "index").map((r) => r.name), STORE_INDEXES.map((n) => "t_beta__" + n));
  assert.equal(beta().length, 17);
  for (const n of ["rv_meta", "config_log", "lv_log", "tenants", "connections"]) {
    assert.equal(db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE name = ?", "t_beta__" + n)[0].n, 0, n + ": shared, never copied");
    assert.equal(db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE name = ?", n)[0].n, 1, n + ": the shared table is there");
  }
  // same isolate: nothing more runs
  const [b0, s0] = [db.batches, db.statements.length];
  await ensureStore(db, "beta");
  assert.deepEqual([db.batches, db.statements.length], [b0, s0], "second call in the same isolate does nothing");
  // a new isolate on an existing copy: only the probe, data kept
  db.sqlite.exec(`INSERT INTO "t_beta__cmp_marks" (app, date, name, who, at) VALUES ('*', '2026-10-01', 'x', 'x@example.test', 't')`);
  const m0 = master();
  _resetSchemaForTests();
  let from = db.statements.length;
  await ensureStore(db, "beta");
  assert.equal(db.statements.slice(from).some((s) => s.includes('"t_beta__')), false, "only the probe ran");
  assert.equal(db.statements.slice(from).filter((s) => s.includes("sqlite_master")).length, 1);
  assert.deepEqual(master(), m0);
  assert.equal(db.q(`SELECT COUNT(*) AS n FROM "t_beta__cmp_marks"`)[0].n, 1, "existing row kept");
  // the batch's last object gone → the whole 17-statement batch runs again
  db.sqlite.exec(`DROP TABLE "t_beta__cmp_ranges_log"`);
  _resetSchemaForTests();
  from = db.statements.length;
  const batches = db.batches;
  await ensureStore(db, "beta");
  assert.equal(db.statements.slice(from).filter((s) => s.includes('"t_beta__')).length, 17);
  assert.equal(db.batches, batches + 2, "the schema batch + the store batch");
  assert.equal(beta().length, 17, "the table is back");
  assert.equal(SCHEMA_VERSION, 13);
  assert.deepEqual(db.q("SELECT v FROM rv_meta WHERE k = 'schema_version'"), [{ v: "13" }]);
  // the copy keeps its partial unique index; the root table is separate
  const flag = (tbl) => db.sqlite.exec(`INSERT INTO ${tbl} (day, app, raised_by, raised_at) VALUES ('2026-10-01', 'a1a1a1a1a1a1', 'x@example.test', 't')`);
  flag(`"t_beta__rv_flags"`);
  throwsConstraint(() => flag(`"t_beta__rv_flags"`));
  flag("rv_flags");
  assert.equal(db.q("SELECT COUNT(*) AS n FROM rv_flags")[0].n, 1);
  // a failed creation is not cached: the next request retries
  const db2 = new FakeD1();
  await ensureSchema(db2);
  db2.failNext = new Error("D1_ERROR: test");
  await assert.rejects(ensureStore(db2, "beta"));
  await ensureStore(db2, "beta");
  assert.equal(db2.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE name LIKE 't\\_beta\\_\\_%' ESCAPE '\\'")[0].n, 17, "retried");
  // the tenant id is checked (it sits inside quotes, never SQL)
  assert.throws(() => storeDb(db, "a b"), (e) => e.status === 400 && e.extra.field === "t");
  assert.equal(storeDb(db, ""), db);
  // /i: an upper-case table name is swapped too (SQLite matches names in any case)
  from = db.statements.length;
  assert.equal(await storeDb(db, "beta").prepare("SELECT COUNT(*) AS n FROM RV_STATE").first("n"), 0);
  assert.equal(db.statements[from], 'SELECT COUNT(*) AS n FROM "t_beta__RV_STATE"');
  const src = (f) => readFileSync(fileURLToPath(new URL("../src/" + f, import.meta.url)), "utf8");
  const JS_NAMES = new Set(["CMP_COLS", "CMP_DAYS", "CMP_KEYS", "CMP_SPAN_MAX"]);
  for (const m of src("db.js").match(/\b(?:rv|cmp)_\w+/gi)) assert.ok(m === m.toLowerCase() || JS_NAMES.has(m), m);
  // isolation facts: every table STORE_DDL does not copy is shared on purpose; no store name holds "__"
  const created = (list) => list.map((s) => /^CREATE TABLE IF NOT EXISTS (\w+)/.exec(s)).filter(Boolean).map((m) => m[1]);
  const shared = created(splitSql(SCHEMA)).filter((n) => !created(STORE_DDL).includes(n));
  assert.deepEqual(new Set(shared), new Set(["rv_meta", "config_log", "lv_log", "tenants", "users", "user_tenants", "section_off", "audit_log", "tenant_accounts", "connections"]));
  for (const s of STORE_DDL) for (const n of s.match(/\b(?:rv|cmp)_\w+/g)) assert.equal(n.includes("__"), false, n);
  // no store query is prepared outside db.js (on the raw binding)
  const dir = fileURLToPath(new URL("../src/", import.meta.url));
  for (const f of readdirSync(dir).filter((x) => x.endsWith(".js") && x !== "db.js")) {
    for (const line of src(f).split("\n")) {
      const tl = line.trim();
      if (tl.startsWith("*") || tl.startsWith("/*")) continue;
      const code = line.split("//")[0];
      assert.equal(/\b(?:rv_(?!meta\b)|cmp_)\w+/i.test(code), false, f + ": " + tl);
    }
  }
});
