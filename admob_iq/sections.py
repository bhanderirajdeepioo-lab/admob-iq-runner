"""Section registry (review_worker/src/sections.json) and the partner copy of the dashboard.

The registry says which dashboard key / site file / URL belongs to which section. Next to the owner's whole
dashboard.json.gz the build writes `sec/_core.json.gz` (shared keys, minus the registry's strip fields) plus one
`sec/<id>.json.gz` per section (its keys + the stripped values under "__strip__"), so the Worker can serve a tenant
only the sections it may see. split() then merge is round-trip exact. Python mirrors the Worker's classify() for files."""

import gzip
import json
import os
import re
import sys
from pathlib import Path

REG_PATH = Path(__file__).resolve().parents[1] / "review_worker" / "src" / "sections.json"
JS_PATH = REG_PATH.with_name("sections.js")
_ID = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
_SEC_FILE = re.compile(r"^sec/([a-z][a-z0-9_]{0,23})\.json\.gz$")
_cache = {}


def validate(reg):
    if not isinstance(reg, dict) or reg.get("v") != 1:
        raise ValueError("registry: v must be 1")
    shared, secs = reg.get("shared"), reg.get("sections")
    if not isinstance(shared, dict) or not isinstance(secs, list):
        raise ValueError("registry: shared / sections missing")
    ids = set()
    for s in secs:
        sid = s.get("id") if isinstance(s, dict) else None
        if not isinstance(sid, str) or not _ID.match(sid):
            raise ValueError(f"registry: bad section id {sid!r}")
        if sid in ids:
            raise ValueError(f"registry: duplicate section id {sid}")
        ids.add(sid)
    seen = {}
    for owner, part in [("shared", shared), ("owner", reg.get("owner_only") or {})] + [(s["id"], s) for s in secs]:
        for kind in ("tabs", "keys", "files", "prefixes"):
            for item in part.get(kind) or []:
                if (kind, item) in seen:
                    raise ValueError(f"registry: {kind[:-1]} {item!r} in both {seen[(kind, item)]} and {owner}")
                seen[(kind, item)] = owner
    for s in secs:
        for n in s.get("needs") or []:
            if n not in ids or n == s["id"]:
                raise ValueError(f"registry: section {s['id']} needs {n!r}")
        for e in s.get("strip") or []:
            w = e.get("when")
            if (e.get("key") not in shared["keys"] or not isinstance(e.get("list"), str) or not e.get("id")
                    or not e.get("fields") or not (w is None or (isinstance(w, dict) and w.get("field") and isinstance(w.get("in"), list)))):
                raise ValueError(f"registry: section {s['id']} has a bad strip entry {e.get('key')!r}")
    # D35: the features a team person can be given (ACCESS_SPEC §1.2): a section's id, its money kind, the per-app file prefixes
    for t in reg.get("team") or []:
        if (not isinstance(t, dict) or t.get("id") not in ids or t.get("money") not in (None, "rev", "spend")
                or not isinstance(t.get("label"), str) or not t.get("prefixes")
                or not all(isinstance(x, str) and x for x in t["prefixes"])):
            raise ValueError(f"registry: bad team feature {t!r}")
    apis = list(shared.get("api") or []) + list((reg.get("owner_only") or {}).get("api") or [])
    for s in secs:
        apis += s.get("api") or []
    for a in apis:
        if not isinstance(a, str) or not a.startswith("/api/"):
            raise ValueError(f"registry: api {a!r} must start with /api/")


def load(path=REG_PATH):
    k = str(path)
    if k not in _cache:
        with open(path, encoding="utf-8") as f:
            reg = json.load(f)
        validate(reg)
        _cache[k] = reg
    return _cache[k]


def key_owner(reg=None):
    reg = reg or load()
    out = {k: "shared" for k in reg["shared"]["keys"]}
    for s in reg["sections"]:
        out.update({k: s["id"] for k in s["keys"]})
    return out


def classify(rel, reg=None):
    """Site-relative file path (no leading '/') → "shared" | section id | None (unclassified: fails closed)."""
    reg = reg or load()
    p = "/" + rel
    if "%" in p or "\\" in p or ".." in p or "//" in p:
        return None
    if rel == "":
        return "shared"
    own = reg.get("owner_only") or {}
    if rel in own.get("files", []) or rel.startswith(tuple(own.get("prefixes", []))):
        return "owner"
    m = _SEC_FILE.match(rel)
    if m:
        return m.group(1) if any(s["id"] == m.group(1) for s in reg["sections"]) else None
    owners = [("shared", reg["shared"])] + [(s["id"], s) for s in reg["sections"]]
    for o, part in owners:
        if rel in part["files"]:
            return o
    best, best_o = "", None
    for o, part in owners:
        for pre in part["prefixes"]:
            if rel.startswith(pre) and len(pre) > len(best):
                best, best_o = pre, o
    return best_o


def effective_off(off_ids, reg=None):
    reg = reg or load()
    needs = {s["id"]: s["needs"] for s in reg["sections"]}
    off = set(off_ids)
    while True:
        more = {i for i, n in needs.items() if i not in off and off & set(n)}
        if not more:
            return off
        off |= more


def _rows(val, path, fn):
    """fn(list) applied to the list at dotted `path` inside val; copies only what it changes (val is never mutated)."""
    if not path:
        return fn(val) if isinstance(val, list) else val
    if isinstance(val, dict) and path[0] in val:
        return {**val, path[0]: _rows(val[path[0]], path[1:], fn)}
    return val


def _strip(val, e, got):
    def fn(rows):
        out, seen = [], set()
        for r in rows:
            w = e.get("when")
            if isinstance(r, dict) and (not w or r.get(w["field"]) in w["in"]):
                gone = {k: r[k] for k in e["fields"] if k in r}
                if gone:
                    rid = str(r.get(e["id"]))
                    # a missing or repeated id would drop values at the merge (C-G1) — fail the build, never ship it silently
                    if e["id"] not in r or rid in seen:
                        raise ValueError(f"strip {e['key']}: row id {e['id']!r} missing or repeated")
                    seen.add(rid)
                    got.setdefault(rid, {}).update(gone)
                    r = {k: v for k, v in r.items() if k not in gone}
            out.append(r)
        return out
    return _rows(val, e["list"].split(".") if e["list"] else [], fn)


def _restore(val, e, got):
    return _rows(val, e["list"].split(".") if e["list"] else [],
                 lambda rows: [{**r, **got[str(r.get(e["id"]))]} if isinstance(r, dict) and str(r.get(e["id"])) in got else r
                               for r in rows])


def split(dashboard, reg=None):
    reg = reg or load()
    owner = key_owner(reg)
    core, parts = {}, {}
    for k, v in dashboard.items():
        o = owner.get(k, "shared")           # unknown key stays in core (default ON); check_dashboard reports it
        if o == "shared":
            core[k] = v
        else:
            parts.setdefault(o, {})[k] = v
    # values derived from a section's data but sitting inside a shared key (registry "strip") go to that section's part
    for s in reg["sections"]:
        for e in s.get("strip") or []:
            if e["key"] in core:
                got = {}
                core[e["key"]] = _strip(core[e["key"]], e, got)
                if got:
                    parts.setdefault(s["id"], {}).setdefault("__strip__", {}).setdefault(e["key"], {}).update(got)
    return core, parts


def merge(core, parts, reg=None):
    """The inverse of split(): the whole dashboard (core wins on a clash)."""
    reg = reg or load()
    full = dict(core)
    for part in parts.values():
        for k, v in part.items():
            if k != "__strip__":
                full.setdefault(k, v)
    for s in reg["sections"]:
        got = (parts.get(s["id"]) or {}).get("__strip__") or {}
        for e in s.get("strip") or []:
            if e["key"] in full and e["key"] in got:
                full[e["key"]] = _restore(full[e["key"]], e, got[e["key"]])
    return full


def accounts(dashboard):
    """Every AdMob account id the dashboard mentions anywhere (the Worker locks a partner whose list is not all theirs)."""
    ids = {a.get("account_id") for a in dashboard.get("accounts") or [] if isinstance(a, dict)}
    ids |= {r.get("account_id") for r in dashboard.get("apps_catalog") or [] if isinstance(r, dict)}
    ids |= {r.get("account") for r in dashboard.get("placements") or [] if isinstance(r, dict)}
    ids |= set(dashboard.get("known_accounts") or [])
    return sorted(i for i in ids if isinstance(i, str) and i)


ALIASES = os.path.join("config", "roas_app_aliases.json")   # the build's ROAS aliases (build_static reads the same file)


def android_apps(dashboard, aliases=ALIASES, required=False):
    """D26: the root build's Android packages — app_store_ids (an all-digit id is an App Store one) + the Google Ads
    store ids its alias file joins to its apps (apps with no linked store listing, whose campaigns its ROAS counts) —
    the apps the owner's Google Ads road never gives a partner (the Worker reads _apps.json). An alias file that cannot
    be read raises (write_apps: no list, fail closed); so does a missing one when `required` (the live root build: its
    config copy may not have come)."""
    ids = set((dashboard.get("app_store_ids") or {}).values())
    if required or os.path.exists(aliases):
        with open(aliases, encoding="utf-8") as f:
            al = json.load(f)
        if not isinstance(al, dict):
            raise ValueError("aliases: not an object")
        ids |= {str(k).strip() for k in al}
    return sorted(p for p in ids if isinstance(p, str) and p and not p.isdigit())


def write_apps(out_dir, dashboard, required=False):
    """D26, the root build only: _apps.json (owner-only). No list (the alias file unreadable, or missing when `required`)
    → no file + a health line: the Worker then gives no partner the owner's road (fail closed), never an app that may
    be the root's."""
    path = os.path.join(out_dir, "_apps.json")
    try:
        apps = android_apps(dashboard, required=required)
    except Exception as e:
        print("owner apps list skipped: %s" % type(e).__name__, file=sys.stderr)
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump(apps, f)


def write(out_dir, dashboard, shipgz, reg=None):
    reg = reg or load()
    core, parts = split(dashboard, reg)
    for s in reg["sections"]:                # /api/me lists every section with keys: one missing from this build is {}, never a 404
        if s["keys"]:
            parts.setdefault(s["id"], {})
    sec = os.path.join(out_dir, "sec")
    os.makedirs(sec, exist_ok=True)
    shipgz(sec, "_core.json", core)
    for sid, part in parts.items():
        shipgz(sec, sid + ".json", part)
    keep = {"_core.json.gz"} | {sid + ".json.gz" for sid in parts}
    for n in os.listdir(sec):                # stale files from the private repo's previous site/
        if n not in keep and os.path.isfile(os.path.join(sec, n)):
            os.remove(os.path.join(sec, n))
    with open(os.path.join(out_dir, "_accounts.json"), "w", encoding="utf-8") as f:
        json.dump(accounts(dashboard), f)
    return sorted("sec/" + n for n in keep if n != "_core.json.gz")


def _read_json(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else None
    except (OSError, EOFError, ValueError):
        return None


def read_partner(site_dir, reg=None):
    """What a partner with every section ON puts together from sec/ (the AM3 round trip; the owner reads dashboard.json.gz)."""
    reg = reg or load()
    core = _read_json(os.path.join(site_dir, "sec", "_core.json.gz"))
    if not core:
        return {}
    return merge(core, {s["id"]: _read_json(os.path.join(site_dir, "sec", s["id"] + ".json.gz")) or {} for s in reg["sections"]}, reg)


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def check_dashboard(dashboard, reg=None):
    owner = key_owner(reg)
    return sorted(k for k in dashboard if k not in owner)


def check_site(site_dir, reg=None):
    bad = []
    for root, dirs, files in os.walk(site_dir):
        # partner trees (t/<id>/) are each checked as their own site below; a partner tree has no t/ of its own
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (root == site_dir and d == "t")]
        for n in files:
            rel = os.path.relpath(os.path.join(root, n), site_dir).replace(os.sep, "/")
            if n in ("_headers", "_redirects") and "/" not in rel or n.startswith("."):
                continue
            if classify(rel, reg) is None:
                bad.append(rel)
    tdir = os.path.join(site_dir, "t")
    for i in sorted(os.listdir(tdir)) if os.path.isdir(tdir) else []:
        if os.path.isdir(os.path.join(tdir, i)):
            bad += ["t/" + i + "/" + x for x in check_site(os.path.join(tdir, i), reg)]
    return sorted(bad)


def write_js(reg_path=REG_PATH, js_path=JS_PATH):
    reg = load(reg_path)
    Path(js_path).write_bytes(("// GENERATED from sections.json by python -m admob_iq.sections --write-js — do not edit\n"
                               "export const REG = " + json.dumps(reg, indent=1, sort_keys=False) + ";\n").encode("utf-8"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--write-js"]:
        write_js()
    elif sys.argv[1:2] == ["--check-site"] and len(sys.argv) == 3:
        bad = check_site(sys.argv[2])
        print("\n".join(bad))
        sys.exit(1 if bad else 0)
    else:
        sys.exit("usage: python -m admob_iq.sections --write-js | --check-site DIR")
