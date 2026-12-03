"""All companies (plan 3b) has no build: the page joins every company's live files, so the runner repo holds no All workflow,
merge step, tree or dispatch (design §5 "Deleted", C-A21 automatic part). A static scan of the workflows, the engine and the
cron Worker, plus the dashboard Worker's reserved id; the reviewer part of C-A21 stays a person's check."""

import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = [".github/workflows", "admob_iq", "cron-worker"]   # the build side (the dashboard Worker only serves /t/all/ the page code)
BAD = re.compile(r"\ball\.yml\b|all_merge|ALL_VIEW|FETCH_MODE\s*[:=]\s*['\"]?cache|(?:site/)?t/all/|refs/allgood")


def files():
    for top in SCAN:
        for d, _, fs in os.walk(os.path.join(ROOT, top)):
            for f in fs:
                if f.endswith((".yml", ".yaml", ".py", ".js", ".mjs", ".toml", ".sh")):
                    yield os.path.join(d, f)


@pytest.mark.check("C-A21")
def test_no_all_workflow_merge_step_or_tree_writer():
    assert not os.path.exists(os.path.join(ROOT, ".github", "workflows", "all.yml"))
    assert not os.path.exists(os.path.join(ROOT, "admob_iq", "all_merge.py"))
    hits = []
    for p in files():
        with open(p, encoding="utf-8", errors="replace") as f:
            for n, line in enumerate(f, 1):
                if BAD.search(line):
                    hits.append(f"{os.path.relpath(p, ROOT)}:{n}")
    assert hits == [], "nothing builds, writes or dispatches an All tree"


@pytest.mark.check("C-A21")
def test_cron_worker_dispatches_only_the_root_and_partner_workflows():
    with open(os.path.join(ROOT, "cron-worker", "worker.js"), encoding="utf-8") as f:
        src = f.read()
    assert set(re.findall(r"trigger\(env(?:,\s*\"([^\"]+)\")?\)", src)) == {"", "partner.yml"} and 'file = "refresh.yml"' in src, \
        "refresh.yml (the default) and partner.yml only"


@pytest.mark.check("C-A21")
def test_all_is_never_a_tenant_so_partner_yml_never_gets_t_all():
    # partner.yml builds the tenant its manifest names (from D1's tenants); the Worker refuses the id "all" for a tenant
    with open(os.path.join(ROOT, "review_worker", "src", "tenant.js"), encoding="utf-8") as f:
        src = f.read()
    assert 'export const ALL_ID = "all"' in src and "id === ALL_ID) throw bad(\"id\")" in src
    with open(os.path.join(ROOT, ".github", "workflows", "partner.yml"), encoding="utf-8") as f:
        wf = f.read()
    assert "/api/runner/tenants" in wf, "the partner list comes from the Worker's tenants, never a fixed list"


@pytest.mark.check("C-A21")
@pytest.mark.skipif(not os.environ.get("QA_SITE"), reason="QA_SITE not set")
def test_the_live_data_tree_has_no_all_tree():
    # the data repo's site (QA_SITE, read here only): no t/all/ tree was ever written
    assert not os.path.exists(os.path.join(os.environ["QA_SITE"], "t", "all"))
