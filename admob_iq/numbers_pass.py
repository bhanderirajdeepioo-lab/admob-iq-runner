"""The AdMob and Google Ads numbers on their own clock (the owner, 13 Dec 2026: "1 hr 17 min se update kyu nahi hua? … 30 min pe
rakhaa he na … proper permanent solution").

A full build reads AdMob and Google Ads in its first minutes and then works 25-45 minutes on GA4 and the tabs. The page's numbers
waited for all of it, longer with every tab added. Now a numbers pass (.github/workflows/numbers.yml, every 15 minutes) is the same
build stopped at that point (build_static.build(quick=...)), and lay() puts its blocks and day files over the last full build's site.
Same code and same config as that build (data/last_full, written by refresh.yml's push), so the page is what a full build would show;
GA4 and the tabs stay the full build's, whose own time is "full_at". refresh.yml lays the newest pass over its result as well: a long
run never puts older numbers back. A pass writes nothing into data/: the full build alone keeps the history.

A pass in which a step failed is not published, unless the page already says that this step fails. Each side watches the other: the
one that stopped is named on the page's red banner (check_fresh in the full build, FULL_STALE_MIN in lay)."""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

from . import health

PASS, FULL = "numbers every 15 min", "GA4 and the tabs"     # the two sides' names on the red banner
PASS_STALE_MIN = 45     # (two passes in a row were not published)
FULL_STALE_MIN = 180
PART_MIN = 30           # a pass with a part of AdMob missing waits for the next one, until the page's numbers are this old
PARTS = ("version fetch", "version files", "google ads day-1")      # steps whose failure is such a part
ZONES = "time zones"    # tz_check's fault (its own kind on the page) as a failed step's name
NOT_OURS = ("notify", "build_faults")       # (a pass has no alert settings; its failed steps are in its marker)


def _json(path):
    try:
        with (gzip.open if path.endswith(".gz") else open)(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, EOFError, ValueError):
        return None


def _age(at):
    """Minutes since an ISO moment (none: a very long time)."""
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(at)).total_seconds() / 60
    except (TypeError, ValueError):
        return 1e9


def check_fresh(path):
    """The full build's look at the passes. path: the private repo's numbers.json as this run pulled it (NUMBERS_MARK,
    refresh.yml only, whose first push writes one with no key: the clock starts there)."""
    mark = _json(path) if path else None
    if mark and _age(mark.get("at")) > PASS_STALE_MIN:
        health.fault(PASS, "Stale")


def opened(work, root):
    """refresh.yml, at its push: data/last_full = the code and the config a pass needs to make this build's blocks again."""
    dst, cfg = os.path.join(root, "data", "last_full"), os.path.join(work, "config")
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(cfg, os.path.join(dst, "config"))
    h = hashlib.sha256()
    for d, dirs, files in os.walk(cfg):
        dirs.sort()
        for n in sorted(files):
            with open(os.path.join(d, n), "rb") as f:
                h.update(os.path.relpath(os.path.join(d, n), cfg).encode() + b"\0" + hashlib.sha256(f.read()).digest())
    sha, tree = subprocess.check_output(["git", "-C", work, "rev-parse", "HEAD", "HEAD:admob_iq"], text=True).split()
    with open(os.path.join(dst, "build.json"), "w", encoding="utf-8") as f:
        json.dump({"sha": sha, "key": tree[:12] + "-" + h.hexdigest()[:12]}, f)


def stamp(dashboard, totals, out_dir, data_dir):
    """The end of a pass: out_dir (its day files are there) gets its blocks and its marker."""
    from .build_static import _shipgz
    files = sorted(os.listdir(out_dir))
    blocks = {k: v for k, v in dashboard.items() if k not in NOT_OURS}
    _shipgz(out_dir, "dashboard.json", blocks)
    faults = sorted(health.FAULTS) + [ZONES for f in dashboard.get("build_faults") or () if f.get("kind") == "tz"]
    part = len(totals.get("mediation_unit_errors") or ()) + totals.get("country_errors", 0) + len(totals.get("truncations") or ())
    with open(os.path.join(out_dir, "numbers.json"), "w", encoding="utf-8") as f:
        json.dump({"at": blocks["generated_at"], "key": _json(os.path.join(data_dir, "last_full", "build.json"))["key"],
                   "keys": sorted(blocks), "files": files, "faults": faults, "part": part}, f)


def lay(src, root):
    """The pass in src (numbers.json, dashboard.json.gz, its day files) over root/site, when it is newer and nothing speaks against
    it → "" when laid, else why not (public log: no name of an app, no number of its)."""
    from . import dash_split, deploy_guard, sections
    from .build_static import _shipgz
    site = os.path.join(root, "site")
    mark, last = _json(os.path.join(src, "numbers.json")), _json(os.path.join(root, "data", "last_full", "build.json"))
    if not mark or not mark["key"] or not last:
        return "no pass yet"
    if mark["key"] != last["key"]:
        return "made with another build's code or config"
    live, new = _json(os.path.join(site, "dashboard.json.gz")), _json(os.path.join(src, "dashboard.json.gz"))
    if new["generated_at"] != mark["at"] or mark["at"] <= live["generated_at"]:
        return "not newer than the page"
    said = live.get("build_faults") or []
    steps = {x["name"]: x["error"] for f in said if f.get("kind") == "step" for x in f["steps"]}
    bad = [n for n in mark["faults"] if n not in steps and not (n == ZONES and any(f.get("kind") == "tz" for f in said))]
    if set(bad) - set(PARTS):
        return "failed steps: " + ", ".join(bad)
    if (mark["part"] or bad) and _age(live["generated_at"]) < PART_MIN:
        return "a part of AdMob did not answer"
    d = {**live, **{k: new[k] for k in mark["keys"]}, "full_at": live.get("full_at") or live["generated_at"]}
    health.FAULTS.clear()                        # the banner: the full build's failed steps, and itself once it stopped
    health.FAULTS.update({n: e for n, e in steps.items() if n not in (PASS, FULL)})
    if _age(d["full_at"]) > FULL_STALE_MIN:
        health.fault(FULL, "Stale")
    health.attach(d)
    _shipgz(site, "dashboard.json", d)
    sections.write(site, d, _shipgz)
    sections.write_apps(site, d, required=True)
    dash_split.write(site, _shipgz)
    if not os.path.exists(os.path.join(site, dash_split.NEW + ".gz")):
        raise RuntimeError("the dashboard's parts did not come out")     # (a phone would load the whole file: not published)
    for n in os.listdir(site):
        if n.startswith("bqu_") and n not in mark["files"]:
            os.remove(os.path.join(site, n))
    for n in mark["files"]:
        shutil.copyfile(os.path.join(src, n), os.path.join(site, n))
    if any(os.path.getsize(os.path.join(d, n)) > deploy_guard.MAX_FILE_BYTES for d, _dirs, files in os.walk(site) for n in files):
        raise RuntimeError("a file over the size Cloudflare takes")         # (every deploy would fail: not published)
    shutil.copyfile(os.path.join(src, "numbers.json"), os.path.join(root, "numbers.json"))
    return ""


def main(argv):
    cmd, a, b = argv
    if cmd == "build":           # a = the private repo, b = the output folder; run where data/ and config/ are
        from . import build_static, stage_clock
        health.watch()
        stage_clock.begin(imports=True)
        ok = False
        try:
            build_static.build(out_dir=b, quick=os.path.join(a, "site"))
            ok = True
        finally:
            stage_clock.finish("data", ok=ok)
    elif cmd == "lay":
        print(lay(a, b) or "laid")
    elif cmd == "opened":
        opened(a, b)
    else:
        raise SystemExit("usage: python -m admob_iq.numbers_pass build PRIVATE OUT | lay SRC PRIVATE | opened WORK PRIVATE")


if __name__ == "__main__":
    main(sys.argv[1:])
