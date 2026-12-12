"""dashboard.json.gz in parts for the owner's page (12 Dec 2026: "data dikhne me bahot time lag raha he", "mobile me hi nahi aa raha").

The whole file is ~9 MB, only its newest days change, and a phone downloaded all of it at every open. Next to it (it stays:
the page's fallback and what every other reader reads) the root build writes
  dashboard_new.json.gz         the dashboard without the days the pieces hold (~1 MB), asked at every open; its "__old__" = {"v": the
                                pieces in order, "whole": the series that come whole here, "n": its size at the last full cut};
  dashboard_old_<v>.json.gz     a piece {series: its rows of some older days} (~1 MB), kept on the device. <v> is its content: a piece
                                never changes, so a device downloads each one once and a cut download loses one piece only.
The same pieces stay from build to build. A series whose older days changed since then comes whole in the new part. Once the new
part grew by SLACK, the days that are old by now become one more piece; if that does not help, everything is cut afresh.
Put together = dashboard.json.gz exactly, checked before anything is written; else there are no parts and the page reads the
whole file. The page's side: frontend/index.html dashParts."""
import gzip
import hashlib
import json
import os
import sys
import zlib
from collections import Counter
from datetime import date, timedelta

NEW, OLD = "dashboard_new.json", "dashboard_old_%s.json"
KEEP_DAYS = 10          # the newest days are always in the new part: AdMob still corrects them
ROWS = 100_000          # day rows in a piece of a full cut (~1 MB)
SLACK = 400_000         # bytes the new part may grow (~three weeks of days) before they become a piece
PIECES = 24


def _series(d):
    """Every daily list of the dashboard → (the dict it is in, its key there, its name)."""
    for p in d.get("placements") or []:
        for f in ("daily", "hist"):
            if isinstance(p.get(f), list):
                yield p, f, f"p/{p['id']}/{f}"
    for app, by in (d.get("countries_daily") or {}).items():
        for cc in by:
            yield by, cc, f"c/{app}/{cc}"


def _home(name):
    return name.rsplit("/", 1)[0]


def _cut(d, day, but=()):
    """The days before `day` of every series still in d: one piece. "hist" has no dates: as many rows as its unit's "daily"."""
    s, n = {}, 0
    for at, k, name in _series(d):
        if k != "hist":
            n = sum(r[0] < day for r in at[k])
        if at[k][:n] and name not in but:
            s[name] = at[k][:n]
    return s


def _minus(d, pieces):
    """(The dashboard without the rows the pieces hold, the series that stay whole in it). d itself is not changed."""
    new = {**d, "placements": [dict(p) for p in d.get("placements") or []],
           "countries_daily": {a: dict(by) for a, by in (d.get("countries_daily") or {}).items()}}
    whole = []
    for at, k, name in _series(new):
        o = [r for s in pieces for r in s.get(name, ())]
        if at[k][:len(o)] == o:
            at[k] = at[k][len(o):]
        else:
            whole.append(name)
    return new, whole


def _fresh(d, day):
    """Every day before `day`, in pieces of ~ROWS day rows."""
    rows = Counter(r[0] for at, k, _n in _series(d) if k != "hist" for r in at[k] if r[0] < day)
    ends, n = [], 0
    for x in sorted(rows):
        if n and n + rows[x] > ROWS:
            ends.append(x)
            n = 0
        n += rows[x]
    out = []
    for e in ends + [day]:
        new, whole = _minus(d, out)
        out.append(_cut(new, e, whole))
    return [s for s in out if s]


def join(new, pieces):
    """The parts → the dashboard (the page does the same)."""
    d = json.loads(json.dumps(new))
    whole = d.pop("__old__")["whole"]
    for at, k, name in _series(d):
        if name not in whole:
            at[k] = [r for s in pieces for r in s.get(name, ())] + at[k]
    return d


def _read(out_dir, name):
    with gzip.open(os.path.join(out_dir, name + ".gz"), "rt", encoding="utf-8") as f:
        return json.load(f)


def _size(obj):
    return len(gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))


def _v(piece):
    return hashlib.sha256(json.dumps(piece, separators=(",", ":")).encode()).hexdigest()[:12]


def _parts(d, last, n):
    """(the new part, the pieces): the last build's pieces while the new part stays small, else one more, else all cut afresh."""
    day = (date.fromisoformat(d["today_date"]) - timedelta(days=KEEP_DAYS)).isoformat()
    if last:
        new, whole = _minus(d, last)
        if _size(new) <= n + SLACK:
            return {**new, "__old__": {"whole": whole, "n": n}}, last
        more = last + [_cut(new, day, whole)]
        new, whole = _minus(d, more)
        if len(more) <= PIECES and _size(new) <= n + SLACK // 2:
            return {**new, "__old__": {"whole": whole, "n": n}}, more
    cut = _fresh(d, day)
    new, whole = _minus(d, cut)
    return {**new, "__old__": {"whole": whole, "n": _size(new)}}, cut


def _clear(out_dir, keep=()):
    for f in os.listdir(out_dir):
        if f == NEW + ".gz" or f.startswith(OLD.split("%")[0]) and f not in keep:
            os.remove(os.path.join(out_dir, f))


def write(out_dir, shipgz):
    """The parts of the dashboard.json.gz just written. out_dir still has the last build's parts. Never raises."""
    try:
        last, n = [], 0
        try:
            ref = _read(out_dir, NEW)["__old__"]
            last, n = [_read(out_dir, OLD % v) for v in ref["v"]], int(ref["n"])
            if [_v(s) for s in last] != ref["v"]:
                last = []                                       # (not what their names say)
        except (OSError, ValueError, KeyError, TypeError, EOFError, zlib.error):
            pass                                                # (none yet, or not readable: all cut afresh)
        _clear(out_dir, {OLD % _v(s) + ".gz" for s in last})    # never the last build's numbers, whatever happens below
        d = _read(out_dir, "dashboard.json")
        home = {_home(name) for _at, _k, name in _series(d)}
        if not home:                                            # no days yet: nothing to part
            return _clear(out_dir)
        # a unit / an app that left the dashboard leaves the pieces too
        last = [s for s in ({k: r for k, r in s.items() if _home(k) in home} for s in last) if s]
        new, pieces = _parts(d, last, n)
        if join(new, pieces) != d:
            raise ValueError("the parts are not the whole")
        new["__old__"]["v"] = [_v(s) for s in pieces]
        for v, s in zip(new["__old__"]["v"], pieces):
            if not os.path.exists(os.path.join(out_dir, OLD % v + ".gz")):
                shipgz(out_dir, OLD % v, s)
        _clear(out_dir, {OLD % v + ".gz" for v in new["__old__"]["v"]})
        shipgz(out_dir, NEW, new)
    except Exception as e:
        try:
            _clear(out_dir)
        except OSError:
            pass
        print(f"dashboard split skipped: {type(e).__name__}", file=sys.stderr)
