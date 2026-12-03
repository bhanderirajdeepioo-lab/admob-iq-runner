"""QA checker: runs tests tagged with plan check ids and writes a pass/fail table outside the repo."""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\|\s*(C-[A-Za-z0-9]+)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*$")
TAP = re.compile(r"^\s*(not ok|ok) \d+ - (.*?)(\s+#\s*(SKIP|TODO).*)?$")
PH = re.compile(r"(\d+)(b?)")   # a "b" part (3b) comes after its phase and before the next one: 3 < 3b (3.5) < 4
CELL = re.compile(r"\s*\d+b?(?:\s*[–-]\s*\d+b?)?\s*")   # a plan phase cell: "3", "1–2", "3b", "3b–4"


def phase_num(s):
    m = re.fullmatch(r"\s*(\d+)(b?)\s*", str(s))
    if not m:
        raise ValueError(f"phase {s!r}")
    return int(m.group(1)) + (0.5 if m.group(2) else 0)


def phase_txt(n):
    return f"{int(n)}b" if n % 1 else str(int(n))


def parse_plan(text):
    out = []
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        cid, txt, how, ph = m.groups()
        if ph.startswith("har"):
            n = mx = 0
        else:
            if not CELL.fullmatch(ph):   # "3B", "3 b", "3.5"… are typos: stop loudly instead of guessing a phase
                print(f"phase samajh nahi aaya: {cid} {ph!r}", file=sys.stderr)
                sys.exit(2)
            nums = [int(a) + (0.5 if b else 0) for a, b in PH.findall(ph)]
            n, mx = min(nums), max(nums)
        out.append({"id": cid, "text": txt, "how": how, "phase_min": n, "phase_max": mx})
    if not out:
        sys.exit(2)
    return out


def parse_tap(text):
    out = []
    for line in text.splitlines():
        m = TAP.match(line)
        if m:
            out.append({"name": m.group(2),
                        "outcome": "skipped" if m.group(4) == "SKIP" else "failed" if m.group(1) == "not ok" else "passed"})
    return out


def _tap_results(tap):
    return [{"nodeid": t["name"],
             "checks": re.findall(r"\[(C-[A-Za-z0-9]+(?:@\d+b?)?)\]", re.match(r"(?:\[C-[A-Za-z0-9]+(?:@\d+b?)?\])*", t["name"]).group(0)),
             "outcome": t["outcome"]} for t in tap]


def decide(checks, phase, results, review):
    """results: [{"nodeid","checks","outcome"}]. A tag "C-D8@2" counts for C-D8 and marks a test of phase 2.
    Returns (rows, unknown_tags)."""
    known = {c["id"] for c in checks}
    unknown = sorted({i for r in results for i in r["checks"] if i.split("@")[0] not in known})
    rows = []
    for c in checks:
        mine = [r for r in results if c["id"] in {i.split("@")[0] for i in r["checks"]}]
        cnt = {k: sum(r["outcome"] == k for r in mine) for k in ("passed", "failed", "skipped")}
        fails = [r["nodeid"] for r in mine if r["outcome"] == "failed"]
        if c["phase_min"] > phase:
            res, note = "⏳", ""
        elif "reviewer" in c["how"]:
            e = (review or {}).get(c["id"])
            res, note = ("✅" if e["status"] == "pass" else "❌", e.get("note", "")) if e else ("❌", "reviewer report missing")
        elif fails:
            res, note = "❌", ""
        elif cnt["passed"]:
            res, note = "✅", ""
        else:
            res, note = "❌", "sab skip" if mine else "koi test nahi"
        top = f"{c['id']}@{phase_txt(c['phase_max'])}"  # a check spanning phases needs a passing test of its last phase once due
        if res == "✅" and phase >= c["phase_max"] > c["phase_min"] and \
                not any(r["outcome"] == "passed" and top in r["checks"] for r in mine):
            res, note = "❌", f"phase {phase_txt(c['phase_max'])} ka test nahi"
        rows.append({**c, "result": res, "note": note, "counts": cnt, "failures": fails})
    return rows, unknown


def render(rows, meta, unknown=()):
    L = [f"QA phase {meta['phase']} | {meta['time']} | plan {meta['plan']} | site {meta['site']} | review {meta['review']}", "",
         "| Check | Phase | Result | Tests | Kya |", "|---|---|---|---|---|"]
    for r in rows:
        c = r["counts"]
        L.append(f"| {r['id']} | {phase_txt(r['phase_min'])} | {r['result']} | {c['passed']} passed / {c['failed']} failed / "
                 f"{c['skipped']} skipped | {r['text']}{' (' + r['note'] + ')' if r['note'] else ''} |")
    n = lambda s: sum(r["result"] == s for r in rows)
    L += ["", f"{n('✅')} ✅ · {n('❌')} ❌ · {n('⏳')} ⏳"]
    fl = [f"- {r['id']}: {f}" for r in rows for f in r["failures"]]
    if fl:
        L += ["", "Failures", *fl]
    if unknown:
        L += ["", "Unknown check tags", *[f"- {u}" for u in unknown]]
    return "\n".join(L) + "\n"


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--phase", type=phase_num, required=True)
    ap.add_argument("--review")
    ap.add_argument("--site")
    ap.add_argument("--out")
    return ap.parse_args(argv)


def main(argv=None):
    a = parse_args(argv)
    plan = Path(a.plan).resolve()
    out = Path(a.out).resolve() if a.out else plan.parent / "QA_REPORT.md"
    if out == ROOT or ROOT in out.parents:
        print("report repo ke bahar likho", file=sys.stderr)
        return 2
    checks = parse_plan(plan.read_text())

    with tempfile.TemporaryDirectory() as td:
        pj = os.path.join(td, "py.json")
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "QA_PYTEST_JSON": pj}
        if a.site:
            env["QA_SITE"] = str(Path(a.site).resolve())
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "qa.pytest_qa",
                        "-m", "check", "tests"], cwd=ROOT, env=env, timeout=3600, capture_output=True)
        results = json.load(open(pj)) if os.path.exists(pj) else []
    rw = ROOT / "review_worker"
    if rw.is_dir():
        try:
            p = subprocess.run(["node", "--test", "--test-reporter=tap", r"--test-name-pattern=^\[C-", "test/*.test.js"],
                               cwd=rw, timeout=3600, capture_output=True, text=True)
            results += _tap_results(parse_tap(p.stdout))
        except FileNotFoundError:
            pass

    review = None
    if a.review and os.path.exists(a.review):
        review = json.load(open(a.review))
    rows, unknown = decide(checks, a.phase, results, review)
    meta = {"phase": phase_txt(a.phase), "time": datetime.datetime.now().isoformat(timespec="seconds"), "plan": str(plan),
            "site": a.site or "-", "review": a.review or "-"}
    out.write_text(render(rows, meta, unknown))
    s = [l for l in out.read_text().splitlines() if " ✅ · " in l][0]
    print(s)
    print(out)
    return 1 if unknown or any(r["result"] == "❌" and r["phase_min"] <= a.phase for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
