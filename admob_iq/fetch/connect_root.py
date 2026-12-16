"""Root build on Connect (owner, 16 Dec 2026: "helsy dashboard bhi Connect se chalao, ha he").

The root build's Google tokens are GitHub secrets of other OAuth clients ("slots": one per AdMob account, one per GA4 owner,
the one Google Ads login). start() asks the Worker (/api/runner/root, GitHub OIDC) for the root company's live owner lines
per product and swaps EVERY slot of a product for a line that reads all that slot reads (both sides read live, now); else the
product stays on its GitHub tokens. Later in the run a Worker or Connect failure (no token, or Google refusing one: 401 / 429)
puts that product back on its GitHub tokens for the rest of the run. Off: a partner build, ROOT_CONNECT unset / false, no
OIDC, no host. One door for every root fetcher: access() (google_ads._access_token; the AdMob client's refresh); live() /
drop() / ours() at the GA4 and Google Ads HTTP doors; shows() keeps GA4 discovery to what the slot's GitHub token lists (the
routes stay GitHub's). Nothing here prints: health.TOKENS holds one fixed word per product."""
import os
import re
import threading
import time

import requests

from .. import health

PRODUCTS = ("admob", "ga4", "ads")
CLIENT = "helsy-runner"                 # the Worker's runner marker (partner.yml's GOOGLE_CLIENT_ID), not a Google client
ROW_RE = re.compile(r"cn_[A-Za-z0-9_-]{16}")
HOST_RE = re.compile(r"[a-z0-9.-]{1,253}")
W = {}                                  # the Worker's host + this run's root ticket
SWAP = {}                               # (product, GitHub refresh token) → the Connect line (row id) standing in for it
ON, FELL = set(), set()                 # products switched at start; of them, the ones back on GitHub since
PAIR = {}                               # product → its GitHub client (id, secret)
TOK = {}                                # (product, GitHub refresh token) → (access token, expires at): one mint per slot
SLOT = {}                               # every access token minted for a slot this run → (product, GitHub refresh token)
NEED = {}                               # (product, GitHub refresh token) → what that GitHub token reads (start's check)
GH = {}                                 # a refused Connect access token → the GitHub access token used for it since
_lock = threading.RLock()


def _wanted():
    v = (os.getenv("ROOT_CONNECT") or "").strip().lower()
    return set(PRODUCTS) if v in ("true", "1", "on", "yes") else {p for p in re.split(r"[\s,]+", v) if p in PRODUCTS}


def start(s, accounts):
    """Before the build's first Google call (build_static.build: the numbers pass too) → health.TOKENS {product: word}."""
    from ..ga4_probe import owner_tokens
    for d in (W, SWAP, TOK, SLOT, NEED, GH, health.TOKENS):
        d.clear()
    ON.clear()
    FELL.clear()
    if s.get("partner_build"):
        return
    slots = {"admob": [(a.get("account_id"), a["refresh_token"]) for a in accounts if a.get("refresh_token")],
             "ga4": owner_tokens({"GA4_REFRESH_TOKENS": s.get("ga4_refresh_tokens") or "",
                                  "GA4_REFRESH_TOKEN": s.get("ga4_refresh_token") or ""})[0]
                    if s.get("ga4_client_id") and s.get("ga4_enabled", True) else [],
             "ads": [(s["google_ads_login_customer_id"], s["google_ads_refresh_token"])]
                    if s.get("google_ads_login_customer_id") and s.get("google_ads_refresh_token") else []}
    PAIR.update(admob=(s.get("google_client_id"), s.get("google_client_secret")),
                ga4=(s.get("ga4_client_id"), s.get("ga4_client_secret")),
                ads=(s.get("google_ads_client_id") or s.get("google_client_id"),
                     s.get("google_ads_client_secret") or s.get("google_client_secret")))
    want = {p for p in _wanted() if slots[p]}
    lines = None
    if want:
        try:
            lines = _manifest()
        except Exception:
            pass
    for p in PRODUCTS:
        health.TOKENS[p] = ("none" if not slots[p] else "github:off" if p not in want
                            else "github:worker" if lines is None else _decide(p, slots[p], lines[p], s))


def _manifest():
    """GitHub OIDC → POST /api/runner/root → {product: [row id]}; W = host + ticket. Raises on anything else."""
    import tomllib
    with open(os.environ["ROOT_CONNECT_TOML"], "rb") as f:
        host = tomllib.load(f)["vars"]["OWNER_HOSTS"].split(",")[0].strip()     # as partner.yml reads it
    if not HOST_RE.fullmatch(host):
        raise ValueError("host")
    jwt = requests.get(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + CLIENT, timeout=20,
                       headers={"Authorization": "bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]}).json()["value"]
    r = requests.post("https://%s/api/runner/root" % host, headers={"Authorization": "Bearer " + jwt},
                      timeout=30, allow_redirects=False)                       # a 3xx (Access sign-in) is a refusal
    j = r.json() if r.status_code == 200 else {}
    if j.get("ok") is not True or not isinstance(j.get("ticket"), str) or not isinstance(j.get("lines"), dict):
        raise ValueError("refused")
    W.update(host=host, ticket=j["ticket"])
    return {p: [x for x in j["lines"].get(p) or [] if isinstance(x, str) and ROW_RE.fullmatch(x)] for p in PRODUCTS}


def _mint(p, row, slot=None):
    """One product's 1-hour token of one line, from the Worker (the vault token never leaves it); `slot` (product, GitHub
    refresh token): kept for that slot, so a token names its slot. start's check mints keep no slot. Raises on any refusal."""
    r = requests.post("https://%s/api/runner/token" % W["host"], timeout=30, allow_redirects=False, data={
        "grant_type": "refresh_token", "client_id": CLIENT, "client_secret": W["ticket"], "refresh_token": row, "product": p})
    j = r.json() if r.status_code == 200 else {}
    t = j.get("access_token")
    if not (isinstance(t, str) and t):
        raise ValueError("refused")
    if slot:
        if SLOT.get(t, slot) != slot:       # one token for two slots: drop() / shows() could not tell them apart
            raise ValueError("shared")
        SLOT[t] = slot
        TOK[slot] = (t, time.time() + min(int(j.get("expires_in") or 0), 3500))
    return t


def _sees(p, s, tok, want=()):
    """The AdMob accounts (of `want`) / GA4 properties / customers under the root's Google Ads login that a token reads;
    raises when unsure."""
    from . import ga4, google_ads
    if p == "admob":                    # accounts.get per account: accounts.list gives only the last one signed in to in the UI
        return {a for a in want if requests.get("https://admob.googleapis.com/v1/accounts/" + a, timeout=30,
                                                headers={"Authorization": "Bearer " + tok}).status_code == 200}
    if p == "ga4":
        info = {}
        got = {x["property_id"] for x in ga4.list_properties(tok, info)}
        if info.get("truncated"):
            raise ValueError("cut")
        return got
    # the call shape the fetch makes (login header; the root's developer token on the GitHub side, none on Connect's: LD9)
    return {a["id"] for a in google_ads._child_accounts(s["google_ads_login_customer_id"], s.get("google_ads_dev_token"), tok)}


def _decide(p, slots, rows, s):
    from .google_ads import _access_token
    if not rows:
        return "github:no_line"
    need = {}                    # GitHub refresh token → what it reads (AdMob: the configured accounts it serves, no call)
    try:
        for key, rt in slots:
            need.setdefault(rt, set()).update({key} if p == "admob" else _sees(p, s, _access_token(*PAIR[p], rt, product=p)))
    except Exception:
        return "github:check"
    have, minted = [], False
    for row in rows:
        try:
            tok = _mint(p, row)
        except Exception:
            continue
        minted = True
        try:
            have.append((row, _sees(p, dict(s, google_ads_dev_token=None), tok, set().union(*need.values()))))
        except Exception:
            pass                        # this line reads none of it (no access, quota, a cut list): it covers nothing
    if not minted:
        return "github:token"
    pick = {rt: next((row for row, got in have if n <= got), None) for rt, n in need.items()}   # each: the first line reading all
    if None in pick.values():
        return "github:coverage"
    SWAP.update({(p, rt): row for rt, row in pick.items()})
    NEED.update({(p, rt): n for rt, n in need.items()})
    ON.add(p)
    return "connect"


def access(p, rt, refused=None):
    """The one token door of every root fetcher → (access token, expires at) of the Connect line standing in for this GitHub
    refresh token, or None: not switched, already back on GitHub, `refused` (the caller's Connect token Google just refused),
    or the Worker / line failing now — then this product is on its GitHub tokens for the rest of the run and the caller
    refreshes at Google exactly as before."""
    row = SWAP.get((p, rt))
    if not row or p in FELL:
        return None
    with _lock:
        if refused is not None and SLOT.get(refused) == (p, rt):
            _fall(p)
            return None
        t = TOK.get((p, rt))
        if not t or t[1] - time.time() < 3300:      # callers keep a token ~1 hour: hand out only a fresh one
            try:
                _mint(p, row, (p, rt))
            except Exception:
                _fall(p)
                return None
        return TOK[(p, rt)]


def _fall(p):
    FELL.add(p)
    health.TOKENS[p] = "github:fallback"


def live(tok):
    """The GA4 / Google Ads HTTP doors: a Connect token refused earlier → the GitHub token used for it since."""
    return GH.get(tok, tok)


def drop(p, tok):
    """A GA4 / Google Ads call answered 401 / 429 to `tok`. A Connect token of a switched product: the product goes back to
    GitHub now → the GitHub access token to retry with; else (a GitHub token, or start's own check) None."""
    from .google_ads import _access_token
    with _lock:
        if tok in GH:
            return GH[tok]
        if p not in ON:
            return None
        q, rt = SLOT.get(tok, (None, None))
        if q != p:
            return None
        _fall(p)
        try:
            GH[tok] = _access_token(*PAIR[p], rt, product=p)          # back on GitHub: refreshed at Google, as before
        except Exception:
            return None
        return GH[tok]


def ours(p, tok):
    """A Connect token of this product (the HELSY Reports web client): Google Ads goes without a developer token (LD9)."""
    return SLOT.get(tok, (None,))[0] == p


def shows(tok, pid):
    """GA4 discovery with a Connect token lists only what its GitHub slot lists: the routes stay GitHub's."""
    slot = SLOT.get(tok)
    return slot is None or slot[0] != "ga4" or pid in NEED.get(slot, ())
