"""Multi-publisher Phase 3: the partner job (.github/workflows/partner.yml) and the root tenant's 3 refresh.yml edits.

Text checks on the parsed workflows plus a shell harness that runs the REAL `run:` texts (bash -e, as GitHub's step shell)
against a local bare repo, with a `curl` shim and env-only git config (the Mac's own git config never enters a test).
Synthetic values only: tenants alpha/beta/gamma, hosts *.example.test, fake tokens."""
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PARTNER = ROOT / ".github" / "workflows" / "partner.yml"
REFRESH = ROOT / ".github" / "workflows" / "refresh.yml"
TID = r"^[a-z0-9][a-z0-9_-]{0,31}$"
KEY43 = "k" * 43
ROOT_SECRETS = ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "ADMOB_ACCOUNTS_JSON", "GOOGLE_ADS_DEVELOPER_TOKEN",
                "GOOGLE_ADS_LOGIN_CUSTOMER_ID", "GOOGLE_ADS_REFRESH_TOKEN", "GOOGLE_ADS_CLIENT_ID",
                "GOOGLE_ADS_CLIENT_SECRET", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SMTP_HOST", "SMTP_PORT",
                "SMTP_USER", "SMTP_PASS", "ALERT_EMAIL_TO", "GA4_CLIENT_ID", "GA4_CLIENT_SECRET", "GA4_REFRESH_TOKENS",
                "GA4_REFRESH_TOKEN", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "FIN_D1_ID"]
# REPORT_TIMEZONE: the root's own AdMob time zone (audit fix 4) — a partner build reads its own account's zone (LP31)
ROOT_ONLY_ENV = set(ROOT_SECRETS) | {"NOTIFY_DRY_RUN", "NUMBERS_MARK", "DEVICE_STAGED_DIR", "SCREENS_STAGED_DIR", "ZONE_CHECK_OUT",
                                     "HEALTH_OUT", "STAGE_NOW_FILE", "REPORT_TIMEZONE",
                                     "ROOT_CONNECT", "ROOT_CONNECT_TOML"}   # the root build on Connect (connect_root)
BUILD_CMD = "python -m admob_iq.build_static > /tmp/build.log 2>&1"


def pub(d):
    return "pub-" + str(d) * 10


# ── workflow text helpers ───────────────────────────────────────────────────────────────────────────────────────────

def load(path=PARTNER, text=None):
    return yaml.safe_load(text if text is not None else Path(path).read_text(encoding="utf-8"))


def steps(wf, job):
    return wf["jobs"][job]["steps"]


def step(wf, job, prefix):
    return next(s for s in steps(wf, job) if str(s.get("name", "")).startswith(prefix))


def run_of(wf, job, prefix):
    return step(wf, job, prefix)["run"]


def pull_run(wf=None):
    return run_of(wf or load(), "build", "Pull this partner")


def build_step(wf=None):
    return step(wf or load(), "build", "Build this partner")


def push_run(wf=None):
    return run_of(wf or load(), "build", "Push this partner")


def plan_run(wf=None):
    return run_of(wf or load(), "plan", "Partners to build")


VARS_D = re.compile(r"^\$\{\{\s*vars\.\w+\s*\|\|\s*'([^']*)'\s*\}\}$")
VARS_E = re.compile(r"^\$\{\{\s*vars\.\w+\s*\}\}$")


def eval_env(env):
    """GitHub's evaluation with no repo variable set: ${{ vars.X || 'd' }} → "d", ${{ vars.X }} → "", literals as written."""
    out = {}
    for k, v in env.items():
        v = str(v)
        m = VARS_D.match(v)
        if m:
            out[k] = m.group(1)
        elif VARS_E.match(v):
            out[k] = ""
        else:
            assert "${{" not in v, k
            out[k] = v
    return out


CLEAR = ROOT_SECRETS + ["REPORT_TIMEZONE", "DEVICE_STAGED_DIR", "SCREENS_STAGED_DIR", "GA4_PROPERTY_ALLOW",
                        "GOOGLE_TOKEN_URI", "PARTNER_BUILD", "PARTNER_NEW_APPS"]


def apply_env(monkeypatch, env):
    for k in CLEAR:
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)


def partner_build_env():
    return eval_env(build_step()["env"])


# ── a small shell reader: comments and line continuations removed, then top-level split ─────────────────────────────

def _scan(s, seps):
    """Split s at the top level (outside quotes, $( ), ( ) and { } groups) on any of seps; '#' comments are dropped."""
    out, cur, st, i = [], [], [], 0
    while i < len(s):
        c, top = s[i], (st[-1] if st else None)
        if top == "'":
            cur.append(c)
            if c == "'":
                st.pop()
            i += 1
            continue
        if c == "\\":
            if s[i + 1:i + 2] == "\n":
                cur.append(" ")
            else:
                cur.append(s[i:i + 2])
            i += 2
            continue
        if top == '"':
            if c == '"':
                st.pop()
            elif s.startswith("$(", i):
                st.append("(")
                cur.append("$(")
                i += 2
                continue
            cur.append(c)
            i += 1
            continue
        if c == "#" and (i == 0 or s[i - 1] in " \t\n"):
            while i < len(s) and s[i] != "\n":
                i += 1
            continue
        if c in "'\"":
            st.append(c)
        elif s.startswith("$(", i):
            st.append("(")
            cur.append("$(")
            i += 2
            continue
        elif c == "(":
            st.append("(")
        elif c == ")" and top == "(":
            st.pop()
        elif c == "{" and (i == 0 or s[i - 1] in " \t\n;") and s[i + 1:i + 2] in (" ", "\n"):
            st.append("{")
        elif c == "}" and top == "{" and s[i - 1] in " \t\n;":
            st.pop()
        if not st:
            sep = next((x for x in seps if s.startswith(x, i)), None)
            if sep and not (sep == "|" and s.startswith("||", i)):
                out.append("".join(cur).strip())
                cur = []
                i += len(sep)
                continue
        cur.append(c)
        i += 1
    out.append("".join(cur).strip())
    return [x for x in out if x]


def segments(text):
    return _scan(text, ["&&", "||", ";", "\n"])


def captures(seg):
    """The $( … ) texts of seg (outermost first, then nested), arithmetic $(( )) left out."""
    out, i = [], 0
    while True:
        i = seg.find("$(", i)
        if i < 0:
            return out
        if seg.startswith("$((", i):
            i += 3
            continue
        depth, j, q = 1, i + 2, None
        while j < len(seg) and depth:
            c = seg[j]
            if q:
                if c == q:
                    q = None
            elif c == "'":
                q = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            j += 1
        inner = seg[i + 2:j - 1]
        out.append(inner)
        out += captures(inner)
        i = j


# ── the public-log rule (test_partner_job_log_is_fixed_lines) ───────────────────────────────────────────────────────

KEYWORDS = ("if ", "then ", "else ", "elif ", "do ")
SHORT = ("set", "mkdir", "rm", "cd", "sleep", "umask", "exit", "break", "continue", "true", "[", "[[")
QUIET = re.compile(r">\s*/dev/null 2>&1$")
SINKS = re.compile(r'(?:>>?|-o)\s*"?(?:/tmp/build\.log|\$GITHUB_OUTPUT|\$RUNNER_TEMP/[\w.-]+|\$(\w+))"?(?:\s+2>(?:&1|/dev/null))?$')


def _count_cap(inner):
    parts = _scan(inner, ["|"])
    return len(parts) >= 2 and parts[-1] in ("wc -l", "jq length")


def _auth_cap(inner):
    return re.fullmatch(r"""printf 'x-access-token:%s' "\$DATA_REPO_TOKEN" \| base64 -w0""", inner) is not None


def _cap_ok(inner):
    return _count_cap(inner) or _auth_cap(inner) or all("2>/dev/null" in p for p in _scan(inner, ["|"]))


def _echo_ok(seg):
    args = seg.split(None, 1)[1] if " " in seg else ""
    if args.startswith('"::add-mask::'):
        return True
    rest = args
    for inner in captures(args):
        if not _count_cap(inner):
            return False
        rest = rest.replace("$(" + inner + ")", "")
    return set(re.findall(r"\$\{?(\w+)", rest)) <= {"i", "n"}


def bad_log_segments(text):
    """Every segment of a run text that could print something other than a fixed line, a count or a mask."""
    bad, rt_files = [], set()
    for seg in segments(text):
        while seg.startswith(KEYWORDS):
            seg = seg.split(" ", 1)[1].strip()
        if seg.endswith(" &"):          # a background command prints to the same log: checked like any other
            seg = seg[:-2].rstrip()
        if seg in ("then", "else", "do", "done", "fi") or seg.startswith("for "):
            continue
        if seg.startswith("{ ") and seg.endswith("}"):
            bad += bad_log_segments(seg[2:-1])
            continue
        if re.fullmatch(r'g\(\) \{ git -c http\.extraheader="AUTHORIZATION: basic \$auth" "\$@"; \}', seg):
            continue
        pipe = _scan(seg, ["|"])
        if len(pipe) > 1:
            if not (re.fullmatch(r"""printf '%s' "\$\w+" \| grep -Eq '[^']+'""", seg)
                    or (len(pipe) == 2 and pipe[0].startswith("jq ") and pipe[0].endswith("2>/dev/null")
                        and pipe[1] == "while IFS= read -r v")):
                bad.append(seg)
            continue
        word = seg.split(None, 1)[0]
        m = re.fullmatch(r'(?:export )?([A-Za-z_]\w*)=(.*)', seg)
        if m:
            if re.fullmatch(r'"\$RUNNER_TEMP/[\w.-]+"', m.group(2)):
                rt_files.add(m.group(1))
            if not all(_cap_ok(c) for c in captures(m.group(2))):
                bad.append(seg)
            continue
        if word in ("echo", "printf"):
            sink = SINKS.search(seg)
            if not (_echo_ok(seg) or (sink and (sink.group(1) is None or sink.group(1) in rt_files))):
                bad.append(seg)
            continue
        if word in SHORT or seg in ("pip install -q -r requirements.txt", "git diff --cached --quiet"):
            continue
        if word == "cp" and seg.startswith("cp -a ") and seg.endswith("2>/dev/null"):
            continue
        if QUIET.search(seg):
            continue
        sink = SINKS.search(seg)
        if sink and (sink.group(1) is None or sink.group(1) in rt_files) and re.search(r"2>(&1|/dev/null)$", seg):
            continue
        bad.append(seg)
    return bad


def masked_before_use(job_steps):
    """[(name, first use before its mask)] for $host, $jwt, $auth and the manifest strings: masks are job-wide, so a
    later step's use counts as masked."""
    late, masked = [], set()
    for st in job_steps:
        segs = segments(st.get("run") or "")
        for name in ("host", "jwt", "auth"):
            if name in masked:
                continue
            mi = next((i for i, x in enumerate(segs) if x == 'echo "::add-mask::$%s"' % name), None)
            for i, x in enumerate(segs[:mi] if mi is not None else segs):
                if re.search(r"\$\{?%s\b" % name, x) and not re.match(r"%s=" % name, x) \
                        and x != '[ -n "$%s" ]' % name:
                    late.append((name, x))
            if mi is not None:
                masked.add(name)
        loop = next((i for i, x in enumerate(segs) if x.startswith("jq -r '[.. | strings] | .[]' \"$M\"")), None)
        reads = [i for i, x in enumerate(segs) if re.search(r'jq -[rc] .*"\$M"', x) and i != loop]
        if "manifest" not in masked:
            late += [("manifest", segs[i]) for i in reads if loop is None or i < loop]
        if loop is not None:
            masked.add("manifest")
    return late


FORBIDDEN = (r"\btail\b", r"cat /tmp", r"set -x", r"::debug", r"curl -v", r"--verbose")


# ── the shell harness (one helper, every shell test) ────────────────────────────────────────────────────────────────

CURL = r'''#!%s
import json, os, sys, time
a = sys.argv[1:]
if os.environ.get("SHIM_SLOW_STEP") and "step=" + os.environ["SHIM_SLOW_STEP"] in a:
    time.sleep(1.5)                  # a slow Worker: this report lands late
with open(os.environ["SHIM_LOG"], "a") as f:
    f.write(json.dumps(a) + "\n")
url = next((x for x in a if x.startswith("https://")), "")
out = a[a.index("-o") + 1] if "-o" in a else None
def say(body):
    if out:
        open(out, "w").write(body)
    else:
        sys.stdout.write(body)
if url.startswith("https://oidc.example.test/"):
    say('{"value":"fake.jwt.x"}')
elif url.endswith("/api/runner/rescan"):
    v = os.environ.get("SHIM_RESCAN", '{"ok":true,"due":0,"done":0,"failed":0,"left":0}')
    if v == "fail":
        sys.exit(22)
    say(v)
elif url.endswith("/api/runner/tenants"):
    say(os.environ.get("SHIM_TENANTS", ""))
elif url.endswith("/api/runner/progress"):
    if os.environ.get("SHIM_PROGRESS") == "fail":
        sys.exit(22)
    say('{"ok":true}')
elif url.endswith("/api/runner/manifest"):
    say(open(os.environ["SHIM_MANIFEST"]).read())
elif "api.github.com/repos/" in url:
    say(os.environ.get("SHIM_SIZE", "{}"))
else:
    sys.exit(22)
'''

WRANGLER = '[vars]\nOWNER_HOSTS = "owner.example.test"\n\n[assets]\ndirectory = "./site"\nrun_worker_first = true\n'


class Sh:
    """A temp cwd/HOME, a bare repo reached as https://github.com/o/r.git, a curl shim, the runner's env."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        for d in ("cwd", "home", "shim", "rt"):
            (self.tmp / d).mkdir()
        self.cwd, self.rt = self.tmp / "cwd", self.tmp / "rt"
        self.log, self.out, self.manifest = self.tmp / "curl.log", self.tmp / "gh_output", self.tmp / "manifest.json"
        self.log.write_text("")
        self.out.write_text("")
        curl = self.tmp / "shim" / "curl"
        curl.write_text(CURL % sys.executable)
        curl.chmod(0o755)
        self.remote = self.tmp / "remote.git"
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git("-C", str(self.remote), "config", "uploadpack.allowFilter", "true")
        self.git("-C", str(self.remote), "config", "uploadpack.allowAnySHA1InWant", "true")
        self.seed = self.tmp / "seed"
        self.git("init", "-q", "-b", "main", str(self.seed))
        self.git("-C", str(self.seed), "remote", "add", "origin", str(self.remote))

    def env(self, **kw):
        url = "url.file://%s.insteadOf" % self.remote
        e = {"HOME": str(self.tmp / "home"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
             "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": url, "GIT_CONFIG_VALUE_0": "https://github.com/o/r.git",
             "GIT_CONFIG_KEY_1": url, "GIT_CONFIG_VALUE_1": "https://x-access-token:tok@github.com/o/r.git",
             "PATH": os.pathsep.join([str(self.tmp / "shim"), os.path.dirname(sys.executable), "/usr/bin", "/bin",
                                      "/usr/sbin", "/sbin"]),
             "ACTIONS_ID_TOKEN_REQUEST_URL": "https://oidc.example.test/?x=1", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "fake",
             "RUNNER_TEMP": str(self.rt), "GITHUB_WORKSPACE": str(self.cwd), "GITHUB_OUTPUT": str(self.out),
             "DATA_REPO": "o/r", "DATA_REPO_TOKEN": "tok", "SHIM_LOG": str(self.log),
             "SHIM_MANIFEST": str(self.manifest), "SHIM_TENANTS": json.dumps({"ok": True, "keys": [KEY43]}),
             "LANG": "C", "LC_ALL": "C"}
        e.update(kw)
        return e

    def git(self, *a, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *a], cwd=cwd,
                              env=self.env(), capture_output=True, check=True).stdout

    def commit(self, files, msg="seed"):
        """files: {path: bytes | str | None (delete)} on top of origin's main."""
        s = str(self.seed)
        if subprocess.run(["git", "-C", s, "fetch", "-q", "origin", "main"], env=self.env(),
                          capture_output=True).returncode == 0:
            self.git("-C", s, "reset", "-q", "--hard", "origin/main")
        for p, v in files.items():
            f = self.seed / p
            if v is None:
                f.unlink()
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(v.encode() if isinstance(v, str) else v)
        self.git("-C", s, "add", "-A")
        self.git("-C", s, "commit", "-q", "-m", msg)
        self.git("-C", s, "push", "-q", "origin", "HEAD:main")

    def tree(self, ref="main"):
        names = self.git("-C", str(self.remote), "ls-tree", "-r", "-z", "--name-only", ref).decode().split("\0")
        return {n: self.git("-C", str(self.remote), "show", "%s:%s" % (ref, n)) for n in names if n}

    def run(self, text, cwd=None, **env):
        return subprocess.run(["bash", "-e", "-c", text], cwd=str(cwd or self.cwd), env=self.env(**env),
                              capture_output=True, text=True, timeout=300)

    def curl_calls(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def outputs(self):
        return self.out.read_text()


def files_under(d):
    d = Path(d)
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}


def pull_partner(sh, manifest):
    """The real partner.yml Pull run text for the manifest's tenant: (result, the build step's exports)."""
    sh.manifest.write_text(json.dumps(manifest))
    r = sh.run(pull_run(), KEY=KEY43)
    return r


def partner_exports(sh):
    """The build step's export lines (its run text up to and incl. `rm -f "$M"`) run for real → {name: value}."""
    run = build_step()["run"]
    pre = run[:run.index('rm -f "$M"') + len('rm -f "$M"')]
    dump = sh.rt / "env.json"
    r = sh.run(pre + '\npython3 -c \'import json,os,sys; json.dump(dict(os.environ), open(sys.argv[1], "w"))\' "%s"' % dump)
    assert r.returncode == 0, r.stderr
    env = json.loads(dump.read_text())
    dump.unlink()
    names = re.findall(r"^\s*export (\w+)=", pre, re.M)
    return {k: env[k] for k in names}


# ── C-D10 ───────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-D10", "C-P5")
def test_partner_job_keeps_the_manifest_off_env_outputs_and_log(tmp_path):
    text = PARTNER.read_text(encoding="utf-8")
    wf = load()
    assert "GITHUB_ENV" not in text
    outs = [(job, st.get("name"), ln.strip()) for job in wf["jobs"] for st in steps(wf, job)
            for ln in (st.get("run") or "").splitlines() if "GITHUB_OUTPUT" in ln]
    assert outs == [("plan", "Partners to build (opaque keys only)", 'echo "keys=$keys" >> "$GITHUB_OUTPUT"'),
                    ("build", "Pull this partner's data (its folders only)",
                     'echo "t=$T" >> "$GITHUB_OUTPUT"     # a step output: the build step cannot change it (masked, never printed)')]
    b = build_step(wf)["run"]
    assert b.index('rm -f "$M"') < b.index("python -m")
    pr = pull_run(wf)
    assert pr.index('M="$RUNNER_TEMP/m.json"; umask 077') < pr.index("api/runner/manifest")
    assert masked_before_use(steps(wf, "build")) == [] and masked_before_use(steps(wf, "plan")) == []
    # for real: every manifest string is masked, the output holds only t, and no value shows outside a mask line
    sh = Sh(tmp_path)
    sh.commit({"wrangler.toml": WRANGLER, "t/beta/data/a.json": "{}"})
    man = {"ok": True, "tenant": "beta", "ticket": "MK_TICKET_q.sig", "admob": [{"account_id": pub(5),
           "refresh_token": "cn_AAAAAAAAAAAAAAAA"}], "ga4": {"cn_BBBBBBBBBBBBBBBB": "cn_BBBBBBBBBBBBBBBB"},
           "ga4_props": ["123"], "ads": {"refresh_token": "cn_BBBBBBBBBBBBBBBB", "login_customer_id": "9876500001"}}
    man["ads_logins"] = [man["ads"], {"refresh_token": "cn_CCCCCCCCCCCCCCCC", "login_customer_id": "9876500002"}]   # D16
    man["new_apps"] = [{"app_id": "ca-app-%s~3" % pub(5), "account_id": pub(5), "name": "MK_NEW_APP"}]                 # D17b
    r = pull_partner(sh, man)
    assert r.returncode == 0, r.stdout + r.stderr
    masks = {ln[len("::add-mask::"):] for ln in r.stdout.splitlines() if ln.startswith("::add-mask::")}
    vals = {"beta", "MK_TICKET_q.sig", pub(5), "cn_AAAAAAAAAAAAAAAA", "cn_BBBBBBBBBBBBBBBB", "123", "9876500001",
            "cn_CCCCCCCCCCCCCCCC", "9876500002", "ca-app-%s~3" % pub(5), "MK_NEW_APP"}
    assert vals <= masks and "owner.example.test" in masks and "fake.jwt.x" in masks
    plain = "\n".join(ln for ln in (r.stdout + r.stderr).splitlines() if not ln.startswith("::add-mask::"))
    assert [v for v in vals | {"owner.example.test", "fake.jwt.x"} if v in plain] == []
    assert sh.outputs() == "t=beta\n"
    assert not (sh.cwd / "_private").exists()
    # the build step's exports delete the manifest before the build runs
    ex = partner_exports(sh)
    assert ex["GOOGLE_CLIENT_SECRET"] == "MK_TICKET_q.sig" and not (sh.rt / "m.json").exists()
    assert ex["GOOGLE_TOKEN_URI"] == "https://owner.example.test/api/runner/token"
    assert json.loads(ex["ADMOB_ACCOUNTS_JSON"]) == man["admob"] and ex["GA4_PROPERTY_ALLOW"] == "123"
    assert json.loads(ex["GA4_REFRESH_TOKENS"]) == man["ga4"]
    assert (ex["GOOGLE_ADS_REFRESH_TOKEN"], ex["GOOGLE_ADS_LOGIN_CUSTOMER_ID"]) == ("cn_BBBBBBBBBBBBBBBB", "9876500001")
    assert json.loads(ex["GOOGLE_ADS_LOGINS"]) == man["ads_logins"]
    assert json.loads(ex["PARTNER_NEW_APPS"]) == man["new_apps"]
    # an older Worker's manifest (no new_apps): no 🆕 app
    r = pull_partner(sh, {k: v for k, v in man.items() if k != "new_apps"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert partner_exports(sh)["PARTNER_NEW_APPS"] == "[]"


def test_partner_push_step_hygiene():
    run = push_run()
    assert 'P="$RUNNER_TEMP/push"' in run and '"https://github.com/$DATA_REPO.git" "$P"' in run and 'cd "$P"' in run
    first = segments(run)
    assert first[0] == "set -uo pipefail" and first[1] == '[[ "$T" =~ ' + TID + ' ]]'   # the whole string, not one line of it
    assert run.index("[[ ") < run.index("rm ")
    assert "_private" not in run


def test_partner_pull_refuses_a_bad_tenant_id_before_any_use(tmp_path):
    pr = pull_run()
    assert pr.count('[[ "$T" =~ ' + TID + ' ]]') == 1 and pr.index("[[ ") < pr.index('"/t/$T/"')
    for i, bad in enumerate(("../x", "beta\n../x", "beta\nx", "")):
        (tmp_path / str(i)).mkdir()
        sh = Sh(tmp_path / str(i))
        sh.commit({"wrangler.toml": WRANGLER, "t/beta/data/a.json": "{}"})
        r = pull_partner(sh, {"ok": True, "tenant": bad, "ticket": "MK_TICKET_q.sig"})
        assert r.returncode == 1 and "::error::partner manifest refused" in r.stdout, repr(bad)
        assert sh.outputs() == "" and not (sh.cwd / "data").exists(), repr(bad)
        assert "/t/" not in (sh.cwd / "_private" / ".git" / "info" / "sparse-checkout").read_text(), repr(bad)


# ── C-L1 ────────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-L1")
def test_partner_job_cleans_the_site_before_push():
    wf = load()
    names = [s.get("name") or "" for s in steps(wf, "build")]
    b = next(i for i, n in enumerate(names) if n.startswith("Build this partner"))
    p = next(i for i, n in enumerate(names) if n.startswith("Push this partner"))
    assert b < p
    run = steps(wf, "build")[b]["run"]
    assert re.search(re.escape(BUILD_CMD) + r' && b=1\s+\[ "\$b" = 1 \] && python -m admob_iq\.partner_clean site >> /tmp/build\.log 2>&1',
                     run.replace("\\\n", " "))
    assert "partner_clean" not in REFRESH.read_text(encoding="utf-8")


# ── C-L3 ────────────────────────────────────────────────────────────────────────────────────────────────────────────

SEND_WORDS = ("TELEGRAM_", "SMTP_", "ALERT_EMAIL_TO", "CLOUDFLARE_", "FIN_D1_ID", "GA4_CLIENT_", "GOOGLE_ADS_CLIENT_",
              "GOOGLE_ADS_DEVELOPER_TOKEN", "STAGED_DIR", "DATA_REPO_TOKEN", "secrets.")


def _env_sends_nothing(wf):
    st = build_step(wf)
    text = "\n".join(list(st["env"]) + [str(v) for v in st["env"].values()] + [st["run"]])
    assert [w for w in SEND_WORDS if w in text] == []
    assert st["env"]["NOTIFY_DRY_RUN"] == "true"


def _no_finance_secret(wf):
    """Over every step's env keys and values and every run text: no finance read secret (fx_finance is lower case)."""
    text = "\n".join(x for job in wf["jobs"] for st in steps(wf, job)
                     for x in list(st.get("env") or {}) + [str(v) for v in (st.get("env") or {}).values()]
                     + [st.get("run") or ""])
    assert [w for w in ("FIN_", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID") if w in text] == []


@pytest.mark.check("C-L3")
def test_partner_job_env_sends_nothing(monkeypatch):
    wf = load()
    _env_sends_nothing(wf)
    _no_finance_secret(wf)
    from admob_iq.config import settings
    apply_env(monkeypatch, partner_build_env())
    assert settings()["notify_dry_run"] is True
    pt = PARTNER.read_text(encoding="utf-8")
    mut = pt.replace(
        '          PARTNER_BUILD: "1"\n', '          PARTNER_BUILD: "1"\n          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}\n')
    with pytest.raises(AssertionError):
        _env_sends_nothing(load(text=mut))
    anchor = "          KEY: ${{ matrix.key }}\n"
    assert pt.count(anchor) == 1
    with pytest.raises(AssertionError):
        _no_finance_secret(load(text=pt.replace(anchor, anchor + "          FIN_D1_ID: ${{ secrets.FIN_D1_ID }}\n")))


@pytest.mark.check("C-L3")
def test_partner_job_log_is_fixed_lines():
    wf = load()
    for job in wf["jobs"]:
        for st in steps(wf, job):
            run = st.get("run")
            if not run:
                continue
            assert bad_log_segments(run) == [], (job, st.get("name"))
            assert [w for w in FORBIDDEN if re.search(w, run)] == [], st.get("name")
            assert re.findall(r"\$\{\{", run) == [], st.get("name")   # runs read env only; ${{ }} stays in env:/with:
        assert masked_before_use(steps(wf, job)) == [], job
    allowed = {"secrets.DATA_REPO", "secrets.DATA_REPO_TOKEN", "matrix.key", "steps.list.outputs.keys",
               "steps.pull.outputs.t", "fromJSON(needs.plan.outputs.keys)"}
    code = "\n".join(ln for ln in PARTNER.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#"))
    exprs = {e.strip() for e in re.findall(r"\$\{\{(.*?)\}\}", code)}
    assert {e for e in exprs if not e.startswith("vars.")} == allowed
    # the rule is not vacuous: a tenant echo, a raw command and a late mask are all caught
    assert bad_log_segments('echo "tenant $T"') and bad_log_segments("git push origin main")
    assert bad_log_segments('jq . "$M"') and not bad_log_segments('echo "pushed on attempt $i"')
    assert bad_log_segments("git push origin main &") and not bad_log_segments("{ git push origin main; } > /dev/null 2>&1 &")
    assert masked_before_use([{"run": 'host=$(x 2>/dev/null)\ncurl "https://$host/a"\necho "::add-mask::$host"'}])


@pytest.mark.check("C-L3")
def test_partner_job_never_deploys_or_schedules(tmp_path):
    wf = load()
    assert wf.get("on", wf.get(True)) == {"workflow_dispatch": None}
    assert wf["permissions"] == {"contents": "read", "id-token": "write"}
    runs = "\n".join(st.get("run") or "" for job in wf["jobs"] for st in steps(wf, job))
    assert not re.search(r"wrangler(?!\.toml)", runs) and "npx" not in runs
    for w in ("compact", "--orphan", "--force", "worker/", "schedule:"):
        assert w not in PARTNER.read_text(encoding="utf-8").lower(), w
    assert re.findall(r"sparse-checkout set --no-cone (.*?) >", pull_run()) == \
        ['/wrangler.toml /data/fx_finance.json /config/fx_month.json "/t/$T/" "/site/t/$T/"']
    assert re.findall(r"sparse-checkout set --no-cone (.*?) >", push_run()) == ['/wrangler.toml "/t/$T/data/" "/site/t/$T/"']
    assert re.findall(r"git add [^\n]*", runs) == ['git add -A -- "t/$T/data" "site/t/$T" > /dev/null 2>&1']
    job = wf["jobs"]["build"]
    assert job["strategy"]["max-parallel"] == 4 and job["strategy"]["fail-fast"] is False
    assert job["if"] == "needs.plan.outputs.keys != '[]'"          # no partner → no empty matrix, no failed hourly run
    ticket_s = int(re.search(r"TICKET_S: (\d+)", (ROOT / "review_worker" / "src" / "runner.js").read_text()).group(1))
    assert job["timeout-minutes"] * 60 < ticket_s                    # the ticket outlives the longest build
    co = [st for st in steps(wf, "build") if str(st.get("uses", "")).startswith("actions/checkout@")]
    assert [st.get("with") for st in co] == [{"persist-credentials": False}]   # no GITHUB_TOKEN in .git/config
    assert job["concurrency"] == {"group": "partner-${{ matrix.key }}", "cancel-in-progress": False}
    plan = plan_run(wf)
    assert plan.index('["assets"]["run_worker_first"] is not True') < plan.index("curl ")
    # the plan job refuses while the Worker does not run on every path, and asks the Worker nothing
    sh = Sh(tmp_path)
    sh.commit({"wrangler.toml": WRANGLER.replace("run_worker_first = true", 'run_worker_first = ["/api/*"]')})
    r = sh.run(plan)
    assert r.returncode == 1 and "::error::worker gate off" in r.stdout and sh.curl_calls() == []
    sh.commit({"wrangler.toml": WRANGLER})
    shutil.rmtree(sh.cwd / "_private")                     # a fresh runner: the refused run's clone is gone
    r = sh.run(plan)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sh.outputs() == "keys=%s\n" % json.dumps([KEY43]) and "partners: 1" in r.stdout
    oidc = "https://oidc.example.test/?x=1&audience=helsy-runner"
    assert [c[-1] for c in sh.curl_calls()] == [oidc, "https://owner.example.test/api/runner/rescan", oidc,
                                                "https://owner.example.test/api/runner/tenants"]
    # a key that is 43 characters plus a final newline ($ matches before it in jq) is refused
    for bad in (KEY43 + "\n", KEY43[:-1] + "\n"):
        shutil.rmtree(sh.cwd / "_private")
        sh.out.write_text("")
        r = sh.run(plan, SHIM_TENANTS=json.dumps({"ok": True, "keys": [bad]}))
        assert r.returncode == 1 and "::error::runner api unreachable" in r.stdout and sh.outputs() == "", repr(bad)


@pytest.mark.check("C-P7")
def test_partner_plan_asks_the_worker_to_rescan_first_logs_counts_only_and_never_stops_on_it(tmp_path):
    plan = plan_run()
    assert plan.index("/api/runner/rescan") < plan.index("/api/runner/tenants")
    sh = Sh(tmp_path)
    sh.commit({"wrangler.toml": WRANGLER})
    r = sh.run(plan, SHIM_RESCAN=json.dumps({"ok": True, "due": 14, "done": 11, "failed": 1, "left": 2}))
    assert r.returncode == 0, r.stdout + r.stderr
    assert [ln for ln in r.stdout.splitlines() if not ln.startswith("::add-mask::")] == \
        ["rescan: 14 due, 11 done, 1 failed, 2 left", "partners: 1"]
    oidc = "https://oidc.example.test/?x=1&audience=helsy-runner"
    calls = sh.curl_calls()
    assert [c[-1] for c in calls] == [oidc, "https://owner.example.test/api/runner/rescan", oidc, "https://owner.example.test/api/runner/tenants"]
    assert calls[1][calls[1].index("--max-time") + 1] == "150" and calls[1][calls[1].index("-X") + 1] == "POST"
    assert sh.outputs() == "keys=%s\n" % json.dumps([KEY43])
    # refused, unreachable or an odd answer: one warning line, no number from it, and the list still goes out
    for bad in ("fail", "{}", "not json", json.dumps({"ok": True, "due": "3", "done": 0, "failed": 0, "left": 0}),
                json.dumps({"ok": False, "due": 3, "done": 0, "failed": 0, "left": 0})):
        shutil.rmtree(sh.cwd / "_private")
        sh.out.write_text("")
        r = sh.run(plan, SHIM_RESCAN=bad)
        assert r.returncode == 0, (bad, r.stdout + r.stderr)
        assert [ln for ln in r.stdout.splitlines() if not ln.startswith("::add-mask::")] == ["::warning::rescan skipped", "partners: 1"], bad
        assert sh.outputs() == "keys=%s\n" % json.dumps([KEY43]), bad


# ── C-L2: the root tenant's finance month rates, its sheet months under them (plan §8, 30 Nov; O6) ───────────────────

BETA_MAN = {"ok": True, "tenant": "beta", "ticket": "MK_TICKET_q.sig", "admob": [{"account_id": pub(5),
            "refresh_token": None}], "ga4": {}, "ga4_props": [], "ads": None}


def fresh_cwd(sh):
    """The next run's empty runner workspace (Pull's _private is already gone)."""
    for d in ("data", "config", "site"):
        shutil.rmtree(sh.cwd / d, ignore_errors=True)


def assert_pull_log_fixed(r, case=None):
    """The Pull's public log is only its masks and the one fixed count line: nothing on stderr (a capture's own error
    text included), no rate, month or value."""
    assert r.stderr == "", (case, r.stderr)
    lines = [ln for ln in r.stdout.splitlines() if not ln.startswith("::add-mask::")]
    assert len(lines) == 1 and re.fullmatch(r"pulled: +\d+ data file\(s\)", lines[0]), (case, r.stdout)


@pytest.mark.check("C-L2")
def test_partner_pull_copies_only_the_root_month_rates(tmp_path):
    sh = Sh(tmp_path)
    beta_cfg = '{"v":1,"manual":{"2026-10":90.0}}'
    # sheet: 2026-08 fills a month finance lacks; 2026-09 is in both (finance wins); a string value, a short key and a
    # non-month key are skipped; "manual" is never copied
    root_cfg = ('{"v":1,"sheet":{"2026-08":83.0,"2026-09":99.0,"2026-06":"MK_ROOT_SV","2026-5":1.5,"MK_ROOT_SK":1},'
                '"manual":{"2026-07":82.0},"MK_ROOT_CFG":1}')
    sh.commit({"wrangler.toml": WRANGLER,
               "data/fx_finance.json": '{"v":1,"at":"2026-11-20T00:00:00Z","r":{"2026-09":84.1,"2026-10":"MK_ROOT_BAD",'
                                       '"MK_ROOT_K":1,"2026-08\\n":1.5,"\\n2026-07":2},"MK_ROOT_FIN":"x"}',
               "config/fx_month.json": root_cfg,
               "config/cpi_levels.json": '{"v":1,"actions":[{"id":"a-000000000001","act":"auto","note":"MK_ROOT_LEVEL"}]}',
               "t/beta/config/fx_month.json": beta_cfg, "t/beta/data/b.json": "{}",
               "t/gamma/data/fx_finance.json": '{"v":1,"r":{"2026-09":70.0},"MK_GAMMA_FIN":1}'})
    r = pull_partner(sh, BETA_MAN)
    assert r.returncode == 0, r.stdout + r.stderr
    assert_pull_log_fixed(r)
    fin = (sh.cwd / "data" / "fx_finance.json").read_bytes()
    assert json.loads(fin) == {"v": 1, "r": {"2026-08": 83.0, "2026-09": 84.1}}   # no "at": the root's read time stays its own
    assert (sh.cwd / "config" / "fx_month.json").read_text() == beta_cfg
    got = {**{"data/" + k: v for k, v in files_under(sh.cwd / "data").items()},
           **{"config/" + k: v for k, v in files_under(sh.cwd / "config").items()}}
    assert [(k, m) for k, v in got.items() for m in (b"MK_ROOT_", b"MK_GAMMA_") if m in v] == []
    assert set(got) == {"data/fx_finance.json", "data/b.json", "config/fx_month.json"}
    # pushed back as Pull copied it: the partner's last good month rates; the root's own files untouched
    before = sh.tree()
    r = sh.run(push_run(), T="beta")
    assert r.returncode == 0 and "pushed on attempt 1" in r.stdout, r.stdout + r.stderr
    after = sh.tree()
    assert after["t/beta/data/fx_finance.json"] == fin
    assert {k: v for k, v in after.items() if k == "data/fx_finance.json" or k.startswith("config/")} \
        == {k: v for k, v in before.items() if k == "data/fx_finance.json" or k.startswith("config/")}
    # no usable sheet (missing, broken, v ≠ 1, no valid month) → today's finance-only answer
    for cfg in ("{broken", '{"v":2,"sheet":{"2026-08":83.0}}', '{"v":1,"sheet":{"2026-8":83.0,"2026-08":"x"}}',
                '{"v":1,"manual":{"2026-08":83.0}}', '{"v":1,"sheet":[83.0]}', None):
        sh.commit({"config/fx_month.json": cfg}, "root cfg")
        fresh_cwd(sh)
        r = pull_partner(sh, BETA_MAN)
        assert r.returncode == 0, (cfg, r.stdout + r.stderr)
        assert_pull_log_fixed(r, cfg)
        assert json.loads((sh.cwd / "data" / "fx_finance.json").read_bytes()) == {"v": 1, "r": {"2026-09": 84.1}}, cfg
    # a missing, broken or empty root finance file keeps the partner's previous copy byte for byte, though the sheet
    # is valid: a sheet-only answer is never written
    sh.commit({"config/fx_month.json": root_cfg}, "root cfg")
    prev = '{"v":1,"r":{"2026-09":80.0}}'
    sh.commit({"t/beta/data/fx_finance.json": prev})
    for bad in ("{broken", '{"v":1,"at":"Z","r":{}}', '{"v":1,"r":{"2026-10":"x"}}', '{"v":2,"r":{"2026-09":1}}', None):
        sh.commit({"data/fx_finance.json": bad}, "root")
        fresh_cwd(sh)
        r = pull_partner(sh, BETA_MAN)
        assert r.returncode == 0, (bad, r.stdout + r.stderr)
        assert_pull_log_fixed(r, bad)
        assert (sh.cwd / "data" / "fx_finance.json").read_text() == prev, bad
    assert "data/fx_finance.json" not in sh.tree()


# ── C-P10: the partner's lock page hears where this run is (D17) ──────────────────────────────────────────────────────

PROGRESS = "https://owner.example.test/api/runner/progress"
FAKE_BUILD = r'''
import os, sys, time
# the build step's `python`: build_static opens two stages as admob_iq/stage_clock.py does (STAGE_NOW_FILE holds the
# open path, replaced atomically) and waits until each one reached the Worker; partner_clean does nothing
if sys.argv[1:3] == ["-m", "admob_iq.build_static"]:
    f = os.environ["STAGE_NOW_FILE"]
    crash = os.environ.get("SHIM_CRASH_AT")
    if crash is not None:            # a build that stops at once: the stage clock kept the stage it stopped at ("-": none)
        with open(f + ".tmp", "w") as t:
            t.write("" if crash == "-" else crash)
        os.replace(f + ".tmp", f)
        sys.exit(1)
    for path in ("admob_fetch/admob_network", "ga4/ga4_cube/ga4_cube_q"):
        with open(f + ".tmp", "w") as t:
            t.write(path)
        os.replace(f + ".tmp", f)
        for _ in range(1000):
            if '"step=%s"' % path.split("/")[0] in open(os.environ["SHIM_LOG"]).read():
                break
            time.sleep(0.01)
    time.sleep(float(os.environ.get("SHIM_BUILD_TAIL", "0")))
    sys.exit(int(os.environ.get("SHIM_BUILD_RC", "0")))
if sys.argv[1:3] == ["-m", "admob_iq.partner_clean"]:
    sys.exit(int(os.environ.get("SHIM_CLEAN_RC", "0")))
'''


def _shim(sh, name, body):
    p = sh.tmp / "shim" / name
    p.write_text(body)
    p.chmod(0o755)


def _posts(sh):
    """[(the Authorization header, the posted field)] of every progress call, in order."""
    return [(c[c.index("-H") + 1], c[c.index("--data-urlencode" if "--data-urlencode" in c else "--data") + 1])
            for c in sh.curl_calls() if c[-1] == PROGRESS]


@pytest.mark.check("C-P10")
def test_partner_job_tells_the_lock_page_where_its_run_is_and_never_logs_or_fails_on_it(tmp_path):
    wf = load()
    for d in ("refused", "run"):
        (tmp_path / d).mkdir()
    ref = Sh(tmp_path / "refused")
    ref.commit({"wrangler.toml": WRANGLER})
    r = pull_partner(ref, {"ok": False})
    assert r.returncode == 1 and "::error::partner manifest refused" in r.stdout and not (ref.rt / "tk").exists()
    sh = Sh(tmp_path / "run")
    sh.commit({"wrangler.toml": WRANGLER, "t/beta/data/a.json": "{}"})
    r = pull_partner(sh, BETA_MAN)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (sh.rt / "tk").read_text() == "MK_TICKET_q.sig\n"
    _shim(sh, "python", "#!" + sys.executable + "\n" + FAKE_BUILD)
    _shim(sh, "sleep", "#!/bin/sh\nexec /bin/sleep 0.05\n")                  # the loop's 60 s
    build = build_step(wf)["run"].replace("/tmp/build.log", str(sh.rt / "build.log"))
    auth = "Authorization: Bearer MK_TICKET_q.sig"

    def build_run(**env):
        sh.log.write_text("")
        (sh.rt / "m.json").write_text(json.dumps(BETA_MAN))   # the Pull's manifest (the step deletes it)
        (sh.rt / "stage_now").unlink(missing_ok=True)          # a fresh runner has none
        return sh.run(build, **env)

    # every ~minute the open top-level stage with this run's ticket, then "built"; a Worker that refuses or is down
    # changes nothing: no log line (bash's own "Terminated" line included), no failed build
    for env in ({}, {"SHIM_PROGRESS": "fail"}):
        r = build_run(**env)
        assert (r.returncode, r.stdout, r.stderr) == (0, "partner build complete\n", ""), env
        p = _posts(sh)
        assert {a for a, _ in p} == {auth}, env
        seen = [d for _, d in p if d.startswith("step=")]
        assert [d for i, d in enumerate(seen) if i == 0 or seen[i - 1] != d] == ["step=admob_fetch", "step=ga4"], env
        assert [d for _, d in p if not d.startswith("step=")] == ["state=built"], env
        assert [d for _, d in p].index("state=built") > [d for _, d in p].index("step=ga4"), env
    # a failed build: its one error line, never "built"
    r = build_run(SHIM_BUILD_RC="1")
    assert (r.returncode, r.stdout, r.stderr) == (1, "::error::partner build failed (details kept off the public log)\n", "")
    assert "state=built" not in [d for _, d in _posts(sh)] and _posts(sh)
    # a whole build whose site checks fail (partner_clean, a file over 25 MiB): "Finishing" (step=teardown), once, last —
    # never the guard's "Final checks" (review 3), never "built"
    big = sh.cwd / "site" / "big.bin"
    for env, size in (({"SHIM_CLEAN_RC": "1"}, 0), ({}, 26214401)):
        if size:
            big.parent.mkdir(parents=True, exist_ok=True)
            with open(big, "wb") as f:
                f.truncate(size)
        r = build_run(**env)
        big.unlink(missing_ok=True)
        assert (r.returncode, r.stdout, r.stderr) == (1, "::error::partner build failed (details kept off the public log)\n", ""), env
        p = [d for _, d in _posts(sh)]
        assert p[-1] == "step=teardown" and p.count("step=teardown") == 1 and "state=built" not in p, (env, p)
    # review 4: a loop report still on its way when the build ends (a slow Worker) lands before that last report, never
    # after it (the loop's TERM waits for its curl)
    r = build_run(SHIM_CLEAN_RC="1", SHIM_SLOW_STEP="ga4", SHIM_BUILD_TAIL="0.5")
    time.sleep(2)                                                           # an orphaned report would have landed
    p = [d for _, d in _posts(sh)]
    assert r.returncode == 1 and p.count("step=ga4") >= 2 and p[-1] == "step=teardown", p
    # D26: a build that stops before the loop's next report (the guard in deploy_guard) → its stage, once, with the
    # ticket, so the owner's page says "Ruka: Final checks"; none kept → no report; a refused report changes nothing
    _shim(sh, "sleep", "#!/bin/sh\nexec /bin/sleep 5\n")                    # the loop never reports in time
    for env, posts in (({"SHIM_CRASH_AT": "deploy_guard/x"}, [(auth, "step=deploy_guard")]),
                       ({"SHIM_CRASH_AT": "deploy_guard/x", "SHIM_PROGRESS": "fail"}, [(auth, "step=deploy_guard")]),
                       ({"SHIM_CRASH_AT": "-"}, [])):
        r = build_run(**env)
        assert (r.returncode, r.stdout, r.stderr) == (1, "::error::partner build failed (details kept off the public log)\n", ""), env
        assert _posts(sh) == posts, env
    for name in ("python", "sleep"):
        (sh.tmp / "shim" / name).unlink()

    # pushed → "pushed" with the ticket; a refused report never fails the push
    for env in ({}, {"SHIM_PROGRESS": "fail"}):
        shutil.rmtree(sh.rt / "push", ignore_errors=True)
        sh.log.write_text("")
        r = sh.run(push_run(wf), T="beta", **env)
        lines = [ln for ln in r.stdout.splitlines() if not ln.startswith("::add-mask::")]
        assert r.returncode == 0 and r.stderr == "" and lines in (["nothing to commit"], ["pushed on attempt 1"]), \
            (env, r.stdout + r.stderr)
        assert _posts(sh) == [(auth, "state=pushed")], env

    # any failed or cancelled step: the last step says "failed", silently; with no ticket (no manifest yet) it sends nothing
    last = step(wf, "build", "Tell the partner's lock page")
    assert last["if"] == "failure() || cancelled()" and steps(wf, "build")[-1] is last
    for env in ({}, {"SHIM_PROGRESS": "fail"}):
        sh.log.write_text("")
        r = sh.run(last["run"], **env)
        assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), env
        assert _posts(sh) == [(auth, "state=failed")], env
    for tk in ("", None):
        if tk is None:
            (sh.rt / "tk").unlink()
        else:
            (sh.rt / "tk").write_text(tk)
        sh.log.write_text("")
        r = sh.run(last["run"])
        assert (r.returncode, r.stdout, r.stderr, sh.curl_calls()) == (0, "", "", []), repr(tk)


# ── C-G1: the root tenant's refresh.yml ──────────────────────────────────────────────────────────────────────────────

def _refresh():
    return load(REFRESH)


def _rrun(prefix):
    return run_of(_refresh(), "refresh", prefix)


ROOT_SEED = {"data/a": "a1", "site/x": "x1", "site/old": "old", "site/dashboard.json.gz": "dash",
             "site/t/beta/y": "y1", "site/t/beta/v": "v1", "t/beta/data/z": "z1", "wrangler.toml": WRANGLER}


@pytest.mark.check("C-G1")
def test_root_refresh_pull_drops_site_t_and_push_keeps_partner_trees(tmp_path):
    sh = Sh(tmp_path)
    sh.commit(ROOT_SEED)
    r = sh.run(_rrun("Pull data + config"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (sh.cwd / "site" / "x").exists() and not (sh.cwd / "site" / "t").exists()
    # a partner pushes between the root tenant's Pull and Push
    sh.commit({"site/t/beta/y": "y2", "site/t/beta/w": "w1", "site/t/beta/v": None, "t/beta/data/z": "z2"}, "partner")
    mid = {k: v for k, v in sh.tree().items() if k.startswith("site/t/")}
    (sh.cwd / "site" / "old").unlink()
    (sh.cwd / "site" / "x").write_text("x2")
    assert "run_worker_first = true" in (sh.cwd / "_private" / "wrangler.toml").read_text()
    r = sh.run(_rrun("Push refreshed data"))
    assert r.returncode == 0, r.stdout + r.stderr
    t = sh.tree()
    assert {k: v for k, v in t.items() if k.startswith("site/t/")} == mid     # run_worker_first = true: kept byte-equal
    assert t["site/t/beta/y"] == b"y2" and t["site/t/beta/w"] == b"w1" and "site/t/beta/v" not in t
    assert t["t/beta/data/z"] == b"z2" and t["site/x"] == b"x2" and "site/old" not in t
    # the Deploy step's input (cd _private, ./site) holds origin's partner trees byte for byte
    origin = {k[len("site/t/beta/"):]: v for k, v in t.items() if k.startswith("site/t/beta/")}
    assert files_under(sh.cwd / "_private" / "site" / "t" / "beta") == origin


@pytest.mark.check("C-L1")
def test_root_push_drops_partner_sites_without_worker_first(tmp_path):
    """Without assets.run_worker_first = true the asset server answers a site/t file before the Worker's gate: the root
    tenant's Push then drops site/t from the private repo (both deploy paths publish no partner tree)."""
    for i, toml in enumerate((WRANGLER.replace("run_worker_first = true", 'run_worker_first = ["/api/*"]'),
                              WRANGLER.replace("run_worker_first = true\n", ""),
                              WRANGLER.replace("[assets]", "[assets"))):
        assert toml != WRANGLER
        (tmp_path / str(i)).mkdir()
        sh = Sh(tmp_path / str(i))
        sh.commit({"data/a": "a1", "site/x": "x1", "site/t/beta/x.json.gz": gzip.compress(b'{"MK_BETA_SITE":1}'),
                   "t/beta/data/y.json": '{"y":1}', "wrangler.toml": toml})
        r = sh.run(_rrun("Pull data + config"))
        assert r.returncode == 0, r.stdout + r.stderr
        (sh.cwd / "data" / "a").write_text("a2")
        (sh.cwd / "site" / "x").write_text("x2")
        (sh.cwd / "site" / "n").write_text("n2")
        r = sh.run(_rrun("Push refreshed data"))
        assert r.returncode == 0 and "pushed on attempt 1" in r.stdout, (i, r.stdout + r.stderr)
        t = sh.tree()
        assert [k for k in t if k.startswith("site/t/")] == [], i
        assert t["t/beta/data/y.json"] == b'{"y":1}' and t["wrangler.toml"] == toml.encode(), i
        own = {"data/" + k: v for k, v in files_under(sh.cwd / "data").items()}
        own.update({"site/" + k: v for k, v in files_under(sh.cwd / "site").items()})
        assert {k: v for k, v in t.items() if k.startswith(("data/", "site/"))} == own, i
        assert not (sh.cwd / "_private" / "site" / "t").exists(), i      # the Deploy step's input holds no partner tree


@pytest.mark.check("C-L1")
def test_partner_push_stops_when_the_gate_goes_off_mid_run(tmp_path):
    """The owner turns run_worker_first off after the plan job's check: a build already running pushes nothing."""
    for i, toml in enumerate((WRANGLER.replace("run_worker_first = true", 'run_worker_first = ["/api/*"]'),
                              WRANGLER.replace("run_worker_first = true\n", ""),
                              WRANGLER.replace("[assets]", "[assets"))):
        (tmp_path / str(i)).mkdir()
        sh = Sh(tmp_path / str(i))
        sh.commit({"wrangler.toml": toml, "site/t/beta/y": "y1", "t/beta/data/z": "z1"})
        (sh.cwd / "data").mkdir()
        (sh.cwd / "data" / "z").write_text("z9")
        (sh.cwd / "site").mkdir()
        (sh.cwd / "site" / "n").write_text("n9")
        before = sh.tree()
        r = sh.run(push_run(), T="beta")
        assert r.returncode == 1 and "::error::worker gate off" in r.stdout and "pushed" not in r.stdout, (i, r.stdout)
        assert sh.tree() == before, i


GIT_SHIM = """#!/bin/sh
# the owner turns the gate off between this build's last fetch and its first push: lands once, then real git
case " $* " in *" push "*) [ -e "$RACE_DONE" ] || { : > "$RACE_DONE"; "$REAL_GIT" -C "$RACE_REMOTE" update-ref refs/heads/main "$RACE_SHA"; } ;; esac
exec "$REAL_GIT" "$@"
"""


@pytest.mark.check("C-L1")
def test_partner_push_rechecks_the_gate_on_every_attempt(tmp_path):
    """The gate goes off while attempt 1 is in flight (its push is rejected): the retry sees it and pushes nothing."""
    sh = Sh(tmp_path)
    sh.commit({"wrangler.toml": WRANGLER, "site/t/beta/y": "y1", "t/beta/data/z": "z1"})
    seed = sh.git("-C", str(sh.remote), "rev-parse", "main").decode().strip()
    sh.commit({"wrangler.toml": WRANGLER.replace("run_worker_first = true", 'run_worker_first = ["/api/*"]')}, "gate off")
    off = sh.git("-C", str(sh.remote), "rev-parse", "main").decode().strip()
    sh.git("-C", str(sh.remote), "update-ref", "refs/heads/main", seed)
    real = shutil.which("git")
    for name, body in (("git", GIT_SHIM), ("sleep", "#!/bin/sh\nexit 0\n")):
        (sh.tmp / "shim" / name).write_text(body)
        (sh.tmp / "shim" / name).chmod(0o755)
    (sh.cwd / "data").mkdir()
    (sh.cwd / "data" / "z").write_text("z9")
    (sh.cwd / "site").mkdir()
    (sh.cwd / "site" / "n").write_text("n9")
    r = sh.run(push_run(), T="beta", REAL_GIT=real, RACE_REMOTE=str(sh.remote), RACE_SHA=off,
               RACE_DONE=str(sh.tmp / "race.done"))
    for name in ("git", "sleep"):
        (sh.tmp / "shim" / name).unlink()                    # the checks below use the real git
    assert (sh.tmp / "race.done").exists(), r.stdout + r.stderr
    assert r.returncode == 1 and "push attempt 1 rejected" in r.stdout and "::error::worker gate off" in r.stdout, r.stdout
    assert "pushed" not in r.stdout
    log = sh.git("-C", str(sh.remote), "log", "--format=%s", "main").decode().split("\n")
    assert [x for x in log if x] == ["gate off", "seed"]
    t = sh.tree()
    assert t["site/t/beta/y"] == b"y1" and t["t/beta/data/z"] == b"z1" and "site/t/beta/n" not in t


@pytest.mark.check("C-G1")
def test_root_compaction_keeps_partner_trees(tmp_path):
    sh = Sh(tmp_path)
    sh.commit(ROOT_SEED)
    assert sh.run(_rrun("Pull data + config")).returncode == 0
    r = sh.run(_rrun("Push refreshed data"))
    assert r.returncode == 0, r.stdout + r.stderr
    before = sh.tree()
    r = sh.run(_rrun("Compact the private repo"), SHIM_SIZE=json.dumps({"size": 2600000}))
    assert r.returncode == 0 and "history compacted" in r.stdout, r.stdout + r.stderr
    assert sh.git("-C", str(sh.remote), "rev-list", "--count", "main").strip() == b"1"
    after = sh.tree()
    assert after["t/beta/data/z"] == before["t/beta/data/z"] == b"z1"
    assert after["site/t/beta/y"] == before["site/t/beta/y"] == b"y1" and after == before


@pytest.mark.check("C-G1")
def test_root_deploy_refuses_over_95000_files(tmp_path):   # plan §8, 30 Nov: Workers Paid, 100,000 files a deploy
    run = _rrun("Deploy the pushed site")
    assert run.index('-z "$CLOUDFLARE_API_TOKEN"') < run.index("cd _private") < run.index("site files:") \
        < run.index("npx -y wrangler")
    lines = run.splitlines()
    i = next(k for k, ln in enumerate(lines) if "site files:" in ln)
    guard = "\n".join(lines[i:i + 2])
    assert "95000" in lines[i + 1]
    site = tmp_path / "site"
    site.mkdir()
    try:
        for k in range(95000):
            (site / str(k)).touch()
        for n, code in ((95000, 0), (95001, 1)):
            if n == 95001:
                (site / "one-more").touch()
            r = subprocess.run(["bash", "-e", "-c", guard], cwd=str(tmp_path), capture_output=True, text=True)
            assert r.returncode == code and "site files: %d" % n in r.stdout
            assert ("::error::" in r.stdout) == bool(code)
    finally:
        shutil.rmtree(site, ignore_errors=True)   # 95,001 files: never left in the kept pytest temp dirs


@pytest.mark.check("C-G1")
def test_partner_job_never_pushes_a_file_over_25_mib(tmp_path):
    wf = load()
    names = [s.get("name") or "" for s in steps(wf, "build")]
    assert names.index(build_step(wf)["name"]) < next(i for i, n in enumerate(names) if n.startswith("Push"))
    run = build_step(wf)["run"].replace("\\\n", " ")
    term = '[ -z "$(find site -type f -size +26214400c 2>/dev/null)" ]'
    assert re.search(r"python -m admob_iq\.partner_clean site >> /tmp/build\.log 2>&1\s+&& " + re.escape(term), run)
    for size, code in ((26214401, 1), (26214400, 0)):
        d = tmp_path / str(size)
        (d / "site" / "sec").mkdir(parents=True)
        with open(d / "site" / "sec" / "big.json.gz", "wb") as f:
            f.truncate(size)
        r = subprocess.run(["bash", "-e", "-c", term], cwd=str(d), capture_output=True, text=True)
        assert r.returncode == code


@pytest.mark.check("C-G1")
def test_partner_push_touches_only_its_own_folders(tmp_path):
    sh = Sh(tmp_path)
    sh.commit(dict(ROOT_SEED, **{"t/gamma/data/g": "g1", "site/t/gamma/g": "g1", "t/beta/config/c.json": "{}"}))
    (sh.cwd / "data").mkdir()
    (sh.cwd / "data" / "z").write_text("z9")
    (sh.cwd / "data" / "n").write_text("n9")
    (sh.cwd / "site" / "sec").mkdir(parents=True)
    (sh.cwd / "site" / "sec" / "s.json").write_text("{}")
    (sh.cwd / "site" / "_headers").write_text("/*\n")
    before = sh.tree()
    r = sh.run(push_run(), T="")
    assert r.returncode == 1 and sh.tree() == before and not (sh.rt / "push").exists()
    r = sh.run(push_run(), T="beta")
    assert r.returncode == 0 and "pushed on attempt 1" in r.stdout, r.stdout + r.stderr
    after = sh.tree()
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    assert changed == {"t/beta/data/z", "t/beta/data/n", "site/t/beta/y", "site/t/beta/v", "site/t/beta/sec/s.json"}
    assert after["t/beta/data/z"] == b"z9" and "site/t/beta/_headers" not in after
    assert after["t/beta/config/c.json"] == b"{}"           # the Worker owns the partner's config: never pushed here
    shutil.rmtree(sh.rt / "push")                          # the next hour's fresh runner, same build output
    r = sh.run(push_run(), T="beta")
    assert r.returncode == 0 and "nothing to commit" in r.stdout


# ── untagged guards ─────────────────────────────────────────────────────────────────────────────────────────────────

def _step_block(text, name):
    lines = text.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.strip() == "- name: " + name)
    j = next((k for k in range(i + 1, len(lines)) if lines[k].lstrip().startswith("- ")
              and len(lines[k]) - len(lines[k].lstrip()) == len(lines[i]) - len(lines[i].lstrip())), len(lines))
    return lines[i:j]


def _vars_lines(block):
    return [ln.strip() for ln in block if re.match(r"\s+[A-Z0-9_]+:\s+\$\{\{ vars\.", ln)
            and not ln.strip().startswith(("NOTIFY_DRY_RUN:", "REPORT_TIMEZONE:", "ROOT_CONNECT:"))]


MIRRORED = {"Install": "Install", "Pull data + config from the PRIVATE repo": "Pull this partner's data",
            "Build dashboard + send alerts": "Build this partner's dashboard",
            "Push refreshed data + site back to the PRIVATE repo": "Push this partner's data"}
ROOT_ONLY_STEPS = ("Extra swap", "Build time per stage", "Time zone check", "Build health", "Deploy guard report",
                   "Data files under GitHub's file size limit", "Deploy the pushed site", "Compact the private repo")
PARTNER_ONLY_STEPS = ["Tell the partner's lock page this run failed (D17)"]   # after the mirrored steps; builds nothing
INPUT_D = re.compile(r"^\$\{\{\s*github\.event\.inputs\.\w+\s*\|\|\s*'([^']*)'\s*\}\}$")


def _vars_guard(refresh_text, partner_text):
    R, P = load(text=refresh_text), load(text=partner_text)
    rb = step(R, "refresh", "Build dashboard + send alerts")
    pb = build_step(P)
    assert _vars_lines(_step_block(refresh_text, rb["name"])) == _vars_lines(_step_block(partner_text, pb["name"]))
    secrets = sorted(k for k, v in rb["env"].items() if "secrets." in str(v))
    assert secrets == sorted(ROOT_SECRETS)
    for k, v in rb["env"].items():
        v = str(v)
        if k in ROOT_ONLY_ENV or VARS_D.match(v) or VARS_E.match(v):
            continue
        m = INPUT_D.match(v)
        assert str(pb["env"].get(k)) == (m.group(1) if m else v), k
    names = [s.get("name") for s in steps(R, "refresh") if s.get("name")]
    for n in names:
        assert n in MIRRORED or n.startswith(ROOT_ONLY_STEPS), n
    pn = [s.get("name") for s in steps(P, "build")]
    assert pn[:2] == [None, None] and pn[2:] == [next(x for x in pn if x and x.startswith(MIRRORED[k])) for k in MIRRORED] \
        + PARTNER_ONLY_STEPS
    assert [n for n in names if n in MIRRORED] == list(MIRRORED)
    assert [s["uses"] for s in steps(R, "refresh") if "uses" in s] == [s["uses"] for s in steps(P, "build") if "uses" in s]
    assert BUILD_CMD in rb["run"] and BUILD_CMD in pb["run"]
    ri, pi = run_of(R, "refresh", "Install"), run_of(P, "build", "Install")
    assert ri.replace("pip install -r", "pip install -q -r", 1) == pi
    pyv = [s["with"]["python-version"] for s in steps(R, "refresh") if "setup-python" in str(s.get("uses"))]
    assert pyv == [s["with"]["python-version"] for s in steps(P, "build") if "setup-python" in str(s.get("uses"))]
    assert R["jobs"]["refresh"]["runs-on"] == P["jobs"]["build"]["runs-on"]
    for seg in segments(rb["run"]):
        while seg.startswith(KEYWORDS):
            seg = seg.split(" ", 1)[1].strip()
        if seg.startswith("export ") or "python -m " in seg:
            assert seg == BUILD_CMD or seg.startswith("python -m admob_iq.res_probe "), seg


def test_partner_vars_lines_equal_refresh():
    rt, pt = REFRESH.read_text(encoding="utf-8"), PARTNER.read_text(encoding="utf-8")
    assert len(_vars_lines(_step_block(pt, build_step()["name"]))) == 120
    _vars_guard(rt, pt)
    anchor = '          REPORT_CURRENCY: "USD"\n'
    assert rt.count(anchor) == 1
    for mut in (rt.replace(anchor, anchor + '          NEW_SWITCH: "1"\n'),
                rt.replace("run: pip install -r requirements.txt", "run: pip install -r requirements.txt pynacl"),
                rt.replace("          date +%s.%N > /tmp/build_wall\n",
                           "          export NEW_X=1\n          date +%s.%N > /tmp/build_wall\n")):
        assert mut != rt
        with pytest.raises(AssertionError):
            _vars_guard(mut, pt)
    for name in ("GA4_PROPERTY_ALLOW", "GOOGLE_TOKEN_URI", "PARTNER_BUILD"):
        assert name not in rt


def test_partner_currency_is_todays():
    env = build_step()["env"]
    assert env["REPORT_CURRENCY"] == "USD" and "REPORT_TIMEZONE" not in PARTNER.read_text(encoding="utf-8")
    hits = [str(p) for p in (ROOT / "admob_iq").rglob("*.py") if "view_currency" in p.read_text(encoding="utf-8")]
    assert hits == [] and "view_currency" not in (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_partner_workflow_privacy():
    # refresh.yml's Phase 3 lines found by their text (a git diff is empty once committed or in a fresh clone)
    lines = REFRESH.read_text(encoding="utf-8").splitlines()
    k = next(i for i, ln in enumerate(lines) if "echo \"site files: $n" in ln)
    added = "\n".join([ln for ln in lines if "multi-publisher Phase 3" in ln] + lines[k:k + 2])
    assert added.count("multi-publisher Phase 3") == 2 and "-le 95000" in added
    for name, text in (("partner.yml", PARTNER.read_text(encoding="utf-8")), ("refresh.yml Phase 3 lines", added)):
        assert not re.search(r"pub-\d", text), name
        assert set(re.findall(r"https?://([^/\s\"']+)", text)) <= {"github.com", "$host"}, name
        assert set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)) <= {"admob-iq-bot@users.noreply.github.com"}, name


@pytest.mark.check("C-P5")
def test_partner_ads_logins_export_and_an_older_manifest(monkeypatch):
    """D16: GOOGLE_ADS_LOGINS = the manifest's ads_logins; a manifest from a Worker before D16 (no ads_logins) gives
    "[]", so the build keeps its one login (GOOGLE_ADS_LOGIN_CUSTOMER_ID) exactly as before."""
    run = build_step()["run"]
    flt = re.search(r"export GOOGLE_ADS_LOGINS=\"\$\(jq -c '([^']+)'", run).group(1)
    jq = lambda doc: subprocess.run(["jq", "-c", flt], input=json.dumps(doc), capture_output=True, text=True,
                                    check=True).stdout.rstrip("\n")
    two = [{"refresh_token": "cn_BBBBBBBBBBBBBBBB", "login_customer_id": "9876500001"},
           {"refresh_token": "cn_CCCCCCCCCCCCCCCC", "login_customer_id": "9876500002"}]
    assert json.loads(jq({"ads": two[0], "ads_logins": two})) == two
    assert jq({"ads": two[0]}) == "[]" and jq({"ads": None, "ads_logins": []}) == "[]"
    from admob_iq.config import settings
    from admob_iq.fetch import google_ads
    apply_env(monkeypatch, dict(partner_build_env(), GOOGLE_ADS_LOGINS=jq({"ads_logins": two})))
    assert google_ads.ads_logins(settings()) == [("9876500001", "cn_BBBBBBBBBBBBBBBB"), ("9876500002", "cn_CCCCCCCCCCCCCCCC")]
    apply_env(monkeypatch, dict(partner_build_env(), GOOGLE_ADS_LOGINS=jq({"ads": two[0]})))
    assert google_ads.routes_for(settings()) is None


@pytest.mark.check("C-P15")
def test_partner_owner_ads_lines_export_and_an_older_manifest(monkeypatch):
    """D26: GOOGLE_ADS_OWNER_LOGINS = the manifest's ads_owner, GOOGLE_ADS_OWNER_APPS = its ads_apps (a comma list),
    GOOGLE_ADS_OWNER_LEFT = its ads_apps_left (apps another company lists too: the build's line), GOOGLE_ADS_OWNER_UNREAD
    = its ads_apps_unread (another company's apps unknown: the build's line); a manifest without them (a Worker before
    D26, no owner line, no app) gives "[]", "", "0" and "0": the build reads no owner line and says nothing."""
    run = build_step()["run"]
    flt = {k: re.search(r"export %s=\"\$\(jq (-[cr]) '([^']+)'" % k, run).groups()
           for k in ("GOOGLE_ADS_OWNER_LOGINS", "GOOGLE_ADS_OWNER_APPS", "GOOGLE_ADS_OWNER_LEFT", "GOOGLE_ADS_OWNER_UNREAD")}
    jq = lambda k, doc: subprocess.run(["jq", flt[k][0], flt[k][1]], input=json.dumps(doc), capture_output=True, text=True,
                                       check=True).stdout.rstrip("\n")
    own = [{"refresh_token": "cn_OW1BBBBBBBBBBBBB", "login_customer_id": "9876500900"},
           {"refresh_token": "cn_OW2CCCCCCCCCCCCC", "login_customer_id": "9876500800"}]
    man = {"ads_owner": own, "ads_apps": ["com.synth.beta", "com.synth.beta2"]}
    assert json.loads(jq("GOOGLE_ADS_OWNER_LOGINS", man)) == own
    assert jq("GOOGLE_ADS_OWNER_APPS", man) == "com.synth.beta,com.synth.beta2"
    assert (jq("GOOGLE_ADS_OWNER_LOGINS", {}), jq("GOOGLE_ADS_OWNER_APPS", {})) == ("[]", "")
    assert (jq("GOOGLE_ADS_OWNER_LEFT", dict(man, ads_apps_left=2)), jq("GOOGLE_ADS_OWNER_LEFT", {})) == ("2", "0")
    assert (jq("GOOGLE_ADS_OWNER_UNREAD", {"ads_apps_unread": 1}), jq("GOOGLE_ADS_OWNER_UNREAD", {})) == ("1", "0")
    from admob_iq.config import settings
    from admob_iq.fetch import google_ads
    apply_env(monkeypatch, dict(partner_build_env(), GOOGLE_ADS_OWNER_LOGINS=jq("GOOGLE_ADS_OWNER_LOGINS", man),
                                GOOGLE_ADS_OWNER_APPS=jq("GOOGLE_ADS_OWNER_APPS", man)))
    assert google_ads.owner_logins(settings()) == [("9876500900", "cn_OW1BBBBBBBBBBBBB"), ("9876500800", "cn_OW2CCCCCCCCCCCCC")]
    assert google_ads.owner_apps(settings()) == {"com.synth.beta", "com.synth.beta2"}
    apply_env(monkeypatch, dict(partner_build_env(), GOOGLE_ADS_OWNER_LEFT=jq("GOOGLE_ADS_OWNER_LEFT", dict(man, ads_apps_left=2))))
    assert settings()["google_ads_owner_left"] == "2"
    apply_env(monkeypatch, dict(partner_build_env(), GOOGLE_ADS_OWNER_UNREAD=jq("GOOGLE_ADS_OWNER_UNREAD", {"ads_apps_unread": 1})))
    assert settings()["google_ads_owner_unread"] == "1"
    apply_env(monkeypatch, dict(partner_build_env(), GOOGLE_ADS_OWNER_LOGINS=jq("GOOGLE_ADS_OWNER_LOGINS", {}),
                                GOOGLE_ADS_OWNER_APPS=jq("GOOGLE_ADS_OWNER_APPS", {})))
    assert not google_ads.owner_on(settings())


def test_partner_empty_ga4_map_is_off(monkeypatch):
    run = build_step()["run"]
    flt = re.search(r"export GA4_REFRESH_TOKENS=\"\$\(jq -r '([^']+)'", run).group(1)
    jq = lambda doc: subprocess.run(["jq", "-r", flt], input=json.dumps(doc), capture_output=True, text=True,
                                    check=True).stdout.rstrip("\n")
    assert jq({"ga4": {}}) == "" and json.loads(jq({"ga4": {"cn_x": "cn_x"}})) == {"cn_x": "cn_x"}
    from admob_iq.config import settings
    from admob_iq.uninstall_build import ga4_cfg
    apply_env(monkeypatch, dict(partner_build_env(), GA4_REFRESH_TOKENS="", GOOGLE_CLIENT_SECRET="MK_TICKET_x"))
    assert ga4_cfg(settings()) is None
    monkeypatch.setenv("GA4_REFRESH_TOKENS", '{"cn_x":"cn_x"}')
    assert ga4_cfg(settings()) is not None                 # control: a map with an owner turns GA4 on
