"""Multi-publisher Phase 3: a partner's site is shown on the owner's origin and holds the partner's own text. Every string
(dict keys too) of every site JSON gets a look-alike for the 7 characters HTML/JS markup needs, so no partner byte can open
a tag, end an attribute or a JS string, form an entity, or start a JS escape. Partner builds only (partner.yml); the root
tenant's build never runs it."""
import gzip, json, os, sys
from .db import write_gz_stable   # the house deterministic gzip (no time, no name: same content = same bytes, db:917-935)
MAP = str.maketrans({"<": "‹", ">": "›", '"': "”", "'": "’", "`": "ˋ", "&": "＆", "\\": "＼"})


def clean(o):
    if isinstance(o, str):
        return o.translate(MAP)
    if isinstance(o, list):
        return [clean(v) for v in o]
    if isinstance(o, dict):
        return {clean(k): clean(v) for k, v in o.items()}
    return o


def clean_site(site):          # a file that does not parse raises: the build step fails, nothing is pushed
    for root, _, files in os.walk(site):
        for n in files:
            gz = n.endswith(".json.gz")
            if gz or n.endswith(".json"):
                p = os.path.join(root, n)
                with (gzip.open if gz else open)(p, "rt", encoding="utf-8") as f:
                    o = json.load(f)
                c = clean(o)
                if c != o:
                    raw = json.dumps(c, ensure_ascii=False, separators=(",", ":")).encode("utf-8")   # key order kept
                    if gz:
                        write_gz_stable(p, raw)
                    else:
                        with open(p, "wb") as f:
                            f.write(raw)


if __name__ == "__main__":
    clean_site(sys.argv[1])
