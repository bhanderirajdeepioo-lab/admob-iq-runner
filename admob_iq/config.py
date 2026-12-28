"""Settings from env + accounts from YAML."""

import os

from . import ga4_final


def _env(name, default=""):
    """os.getenv but treats an UNSET *and* an empty-string value the same.
    GitHub Actions passes unset secrets as "" (not absent), so `int(os.getenv(..,"587"))`
    would blow up on ""; `_env(.., "587")` returns the default instead."""
    v = os.getenv(name)
    return v if v not in (None, "") else default


OFF_WORDS = ("false", "0", "off", "no")


def switch_on(value, default=True):
    """A switch that is ON unless it is set off: unset or empty → default; after strip + lower, "false" / "0" / "off" /
    "no" → off; anything else → on (a rollback typed any usual way turns it off)."""
    v = str(value).strip().lower() if value is not None else ""
    return default if v == "" else v not in OFF_WORDS


def settings() -> dict:
    return {
        "database_url": _env("DATABASE_URL"),
        "fetch_mode": _env("FETCH_MODE", "mock"),
        "rolling_days": int(_env("ROLLING_REPULL_DAYS", "35")),   # cover a full 30-day range (+buffer) so 30d totals are complete, not half-filled
        "report_currency": _env("REPORT_CURRENCY", "USD"),
        "google_client_id": _env("GOOGLE_CLIENT_ID") or None,
        "google_client_secret": _env("GOOGLE_CLIENT_SECRET") or None,
        # Google Ads (MCC) — marketing spend for ROAS. Optional: absent → ROAS screen shows a setup hint.
        "google_ads_dev_token": _env("GOOGLE_ADS_DEVELOPER_TOKEN") or None,
        "google_ads_login_customer_id": _env("GOOGLE_ADS_LOGIN_CUSTOMER_ID").replace("-", "") or None,
        "google_ads_refresh_token": _env("GOOGLE_ADS_REFRESH_TOKEN") or None,
        # D16: a partner build's Google Ads logins, JSON from its manifest (google_ads.ads_logins); 2+ = every one asked
        "google_ads_logins": _env("GOOGLE_ADS_LOGINS"),
        # D26: the owner's Google Ads logins a partner build reads (the manifest's ads_owner, same JSON) + the partner's
        # Android packages (ads_apps, comma list): only their campaigns are kept (google_ads.Owner)
        "google_ads_owner_logins": _env("GOOGLE_ADS_OWNER_LOGINS"),
        "google_ads_owner_apps": _env("GOOGLE_ADS_OWNER_APPS"),
        "google_ads_owner_left": _env("GOOGLE_ADS_OWNER_LEFT"),     # D26: apps another company's AdMob lists too
        "google_ads_owner_unread": _env("GOOGLE_ADS_OWNER_UNREAD"), # D26: "1": another company's apps unknown this run
        # Optional: if the Google Ads refresh token was minted with a DIFFERENT OAuth client than
        # AdMob's, set these; otherwise the AdMob GOOGLE_CLIENT_ID/SECRET is used for Google Ads too.
        "google_ads_client_id": _env("GOOGLE_ADS_CLIENT_ID") or None,
        "google_ads_client_secret": _env("GOOGLE_ADS_CLIENT_SECRET") or None,
        "report_tz": _env("REPORT_TIMEZONE"),   # empty => auto-detect from the AdMob account
        "partner_build": _env("PARTNER_BUILD") == "1",
        "notify_dry_run": _env("NOTIFY_DRY_RUN", "true").lower() == "true",
        "telegram_token": _env("TELEGRAM_BOT_TOKEN"),
        "telegram_chat": _env("TELEGRAM_CHAT_ID"),
        "smtp": {"host": _env("SMTP_HOST"), "port": int(_env("SMTP_PORT", "587")),
                 "user": _env("SMTP_USER"), "pass": _env("SMTP_PASS"),
                 "to": _env("ALERT_EMAIL_TO")},
        # GA4 (uninstall tab). The OAuth client is taken as a PAIR — a refresh token only works with the
        # client that minted it: the GA4_* pair when GA4_CLIENT_ID is set, else the AdMob GOOGLE_* pair.
        "ga4_client_id": (_env("GA4_CLIENT_ID") or _env("GOOGLE_CLIENT_ID")) or None,
        "ga4_client_secret": (_env("GA4_CLIENT_SECRET") if _env("GA4_CLIENT_ID")
                              else _env("GOOGLE_CLIENT_SECRET")) or None,
        "ga4_refresh_tokens": _env("GA4_REFRESH_TOKENS"),    # JSON {owner email: refresh token}
        "ga4_refresh_token": _env("GA4_REFRESH_TOKEN"),      # older single token ("legacy")
        "ga4_owner_unread": _env("GA4_OWNER_UNREAD"),       # D31: "1": the owner's GA4 (its line here) left out this run
        "ga4_enabled": _env("GA4_ENABLED", "true").lower() == "true",
        "ga4_min_hours": float(_env("GA4_MIN_HOURS", "20")),        # fetch each app at most once per ~day
        "ga4_retry_hours": float(_env("GA4_RETRY_HOURS", "3")),     # wait after a failed fetch
        "ga4_refetch_days": int(_env("GA4_REFETCH_DAYS", "14")),    # recent days re-pulled: Firebase adds data up to
                                                                    # ~7 days late, 14 re-reads each day to its end
        "ga4_late_days": int(_env("GA4_LATE_DAYS", "7")),           # the newest 7 days are PROVISIONAL (can still
                                                                    # grow): no "good news" alert from them
        # the GA4 finality knob (admob_iq.ga4_final: GA4_FINAL_DAYS, read once at import; empty: 7): a GA4 day is final
        # once this many days old. Every store's own final lag is ga4_final.lag(<its lag before the knob>)
        "ga4_final_days": ga4_final.FINAL_DAYS,
        "ga4_rebuild_days": int(_env("GA4_REBUILD_DAYS", "28")),    # full self-healing re-pull every ~4 weeks
        "ga4_max_history_days": int(_env("GA4_MAX_HISTORY_DAYS", "1300")),
        "ga4_run_budget_sec": int(_env("GA4_RUN_BUDGET_SEC", "900")),     # stop starting new apps after this
        "ga4_streams_ttl_hours": float(_env("GA4_STREAMS_TTL_HOURS", "168")),   # re-list GA4 streams weekly
        "ga4_active": _env("GA4_ACTIVE", "true").lower() == "true",    # the Active users tab (off: nothing of it
                                                                        # is read, written or printed)
        # the day the GA4 properties' data retention went from 2 to 14 months: a return-data edge 45–100 days before it
        # is said to be that ("none" or any non-date: the reason is never claimed)
        "ga4_retention_changed": _env("GA4_RETENTION_CHANGED", "2026-09-26"),
        # the 💸 Install value tab (SPEC_AB_FINAL §3.4). GA4_IDAY: the install-day GA4 fetch (Q-B / Q-C / Q-T) that
        # feeds it; GA4_VALUE: its engine, lazy files and dashboard key (off: nothing of it is read, written or
        # printed — and nothing is while no app has install-day data yet). Both off until their rollout step
        # (spec §6: 1 = the fetch, 3 = the tab, after the alert replay); refresh.yml passes the repo variables.
        "ga4_iday": _env("GA4_IDAY", "false").lower() == "true",       # rollout step 1 switches it on
        "ga4_value": _env("GA4_VALUE", "false").lower() == "true",     # rollout step 3 switches it on
        "impact_windows": _env("IMPACT_WINDOWS", "true").lower() == "true",  # the update card's 14 / 30 / 60-day
                                                                        # windows + late alerts (off: the 7-day card only)
        # 📦 compare any date: the update card for every day of the last year, precomputed (impact_any_<key>.json.gz;
        # never an alert) — off: none of its files, the site as without it
        "impact_any": _env("IMPACT_ANY", "true").lower() == "true",
        "impact_any_budget_sec": _int_env(("IMPACT_ANY_BUDGET_SEC",), 150),   # its computing per build at most
        "impact_any_workers": _int_env(("IMPACT_ANY_WORKERS",), 2),   # apps rebuilt side by side (0: in the build's
                                                                        # own process; the same files either way)
        # 🧭 Uninstall Studio: the Uninstall tab's All-apps view (uninstall_studio.json.gz, one lazy file; never an alert)
        # — off: no file, no pointer, the tab's older All-apps views exactly as before (a rollback without a code push)
        "uninstall_studio": _env("UNINSTALL_STUDIO", "true").lower() == "true",
        # 🧭 Active users Studio: the Active users tab's All-apps view (active_studio.json.gz, one lazy file; never an
        # alert) — off: no file, no pointer, the tab's older All-apps views exactly as before (a rollback without a code push)
        "active_studio": _env("ACTIVE_STUDIO", "true").lower() == "true",
        # 💸 Install value Studio: the Install value tab's All-apps view (value_studio.json.gz, one lazy file; never an
        # alert) — off: no file, no pointer, the tab's older All-apps views exactly as before (a rollback without a push)
        "value_studio": _env("VALUE_STUDIO", "true").lower() == "true",
        # 👥 Audience tab: who still has each app, who opens it, who went quiet and for how many months (audience.json.gz,
        # one lazy file; never an alert) — off: no file, no pointer, the page without the tab (a rollback without a push)
        "audience_tab": _env("AUDIENCE_TAB", "true").lower() == "true",
        # 🆕 First open tab: first_open → Splash → Home (and Language / Permission / Intro) per app per day, the strict GA4
        # funnel kept for good by fetch.ga4_firstopen (firstopen.json.gz, one lazy file) — off: no file, no pointer
        "firstopen_tab": _env("FIRSTOPEN_TAB", "true").lower() == "true",
        # … its All countries first opens / Splash / Home of a day GA4 sampled from the country store's exact read of it
        # (firstopen_build EXACT COUNTS) — off: every row exactly as before
        "firstopen_exact": _env("FIRSTOPEN_EXACT", "true").lower() == "true",
        # 💰 Revenue by source (Install value tab: Paid / Notification / Organic from GA4's session channel): SOURCE_TAB=false
        # removes its files and pointer without a code push
        "source_tab": _env("SOURCE_TAB", "true").lower() == "true",
        # 📈 eCPM · first session vs returning (a section of the eCPM tab's app page): NVR_TAB=false
        "nvr_tab": _env("NVR_TAB", "true").lower() == "true",
        # 🖼️ Screens tab (scr_*.json.gz: visits and ad impressions per screen, per app): SCREENS_TAB=false removes its
        # files and pointer without a code push
        "screens_tab": _env("SCREENS_TAB", "true").lower() == "true",
        # 📉 CPI vs eCPM tab (cpi.json.gz + cpi_<key>.json.gz: Google Ads CPI vs AdMob eCPM and D0 ROAS per app, the
        # alarm and its alerts): CPI_TAB=false removes its files and pointer without a code push
        "cpi_tab": _env("CPI_TAB", "true").lower() == "true",
        # ⚖️ Breakeven tab of the CPI vs eCPM screen (be_<key>.json.gz per app; its fit and calibration cached daily in
        # data/be_tab): BE_TAB=false removes its files and pointer without a code push (the caches stay)
        "be_tab": _env("BE_TAB", "true").lower() == "true",
        # 🔎 Check now (check_<key>.json.gz per app + check_index.json.gz, the owner only): CHECK_TAB=false removes its files
        # without a code push (its ledger in data/check stays)
        "check_tab": _env("CHECK_TAB", "true").lower() == "true",
        # 🗂 Review Studio: the Review tab's Studio (review/studio/<day>.json.gz, one lazy file per review day, frozen with
        # that day's cards; never an alert) — off: no file, no pointer, the older Review tab exactly as before
        "review_studio": _env("REVIEW_STUDIO", "true").lower() == "true",
        # every change split into "installs ki wajah se" / "asli badlaav" (SPEC_SPLIT): off → no split anywhere, no
        # Telegram tail, the page as before (a rollback without a code push)
        "split": _env("SPLIT", "true").lower() == "true",
        "value_payback_days": _int_env(("VALUE_PAYBACK_DAYS", "VALUE_TARGET_DAYS"), 90),  # H: 30/60/90/180/365
        "value_iap": _env("VALUE_IAP", "false").lower() == "true",      # in-app purchases in "money back"
        "value_cpi": _env("VALUE_CPI", "blended"),                      # the main cost per install
        "value_deduct": _env("VALUE_DEDUCT", "true").lower() == "true", # a per-app deduction rate, when one exists
        "gads_geo": _env("GADS_GEO", "false").lower() == "true",        # Google Ads cost by country (after the probe)
        # 🗄 Google Ads archive (fetch.gads_archive, private data/ only, never shown): the daily settings + change-history
        # archive (ads_archive/), the rows per campaign × day (ads_campaign_day/), spend by hour (ads_hourly/) and, with
        # GADS_GEO, country × day (ads_geo_day/). Off: nothing of it is asked, written or printed; no existing number moves
        "gads_archive": _env("GADS_ARCHIVE", "false").lower() == "true",
        # 🆕 First open "installed but never opened" (fetch.gads_inst_day, private data/ only): Google Play's install count
        # and Google Ads' first opens per app × day × country, every day from the spend history's first. Off: nothing of
        # it is asked, written or printed
        "gads_inst": _env("GADS_INST", "false").lower() == "true",
        # the Install value tab's C (new users by app version) and D (long-term by install month) — no new GA4 call,
        # both read the install-day files; off: nothing of them is computed, written or shown (SPEC_CD_GEO §S.1)
        "value_cd": _env("VALUE_CD", "false").lower() == "true",
        "iday_max_calls": _int_env(("IDAY_MAX_CALLS",), 120),           # install-day GA4 calls per app fetch
        "iday_cty_days": _int_env(("IDAY_CTY_DAYS",), 400),             # how far back countries are read
        # the install-day fetch, extended (fetch.ga4_iday_ext; only with GA4_IDAY): Q-C read in full, late ages 91-427,
        # paid vs organic, ad units by install age, app_remove by country — new files only, every existing cell as it
        # was. IDAY_EXT=false: exactly the fetch without it (its files kept as they are)
        "iday_ext": _env("IDAY_EXT", "true").lower() == "true",
        # 👥 Audience: GA4 active users by install day over the trailing 1, 2, 3 … month windows (fetch.ga4_audience;
        # engine.audience turns them into dead users by months since their last open). Off: nothing of it is read,
        # written or printed. GA4_AUDIENCE_BUDGET_SEC = its own seconds per build (no app is started past it)
        "ga4_audience": _env("GA4_AUDIENCE", "false").lower() == "true",
        "ga4_audience_budget_sec": _int_env(("GA4_AUDIENCE_BUDGET_SEC",), 180),
        # 🆕 First open: GA4 funnel reads (fetch.ga4_firstopen: the screens weekly, a one-time backfill of what GA4 still
        # has, the last 15 days every 6 hours). Off: nothing of it is read, written or printed
        "ga4_firstopen": _env("GA4_FIRSTOPEN", "false").lower() == "true",
        "ga4_firstopen_budget_sec": _int_env(("GA4_FIRSTOPEN_BUDGET_SEC",), 150),
        # 🆕 First open BY COUNTRY: the same strict funnel per country per day, every country (fetch.ga4_firstopen_cc:
        # the backfill of what GA4 still has, the last 3 days every 6 hours, an older day at most once a day until it
        # is final: ga4_final_days above). Off: nothing of it is read, written or printed; GA4_FIRSTOPEN_CC_BUDGET_SEC =
        # its own seconds per build (unset: 0 → the module's BUDGET_SEC)
        "ga4_firstopen_cc": _env("GA4_FIRSTOPEN_CC", "false").lower() == "true",
        "ga4_firstopen_cc_budget_sec": _int_env(("GA4_FIRSTOPEN_CC_BUDGET_SEC",), 0),
        # 🆕 First open BY APP VERSION: the same funnel per version per day (fetch.ga4_firstopen_ver; owner build only,
        # after the country step). Off (here): nothing of it is read, written or printed; the workflows pass 'true'
        "ga4_firstopen_ver": _env("GA4_FIRSTOPEN_VER", "false").lower() == "true",
        # 🆕 First open — the app's OWN events (fetch.ga4_firstopen_ev: first-time users of the developer's step events, GA4's
        # standard report; owner build only, after the First open fetch). Off (here): nothing of it is read, written or
        # printed; the workflow passes 'true'
        "ga4_firstopen_ev": _env("GA4_FIRSTOPEN_EV", "false").lower() == "true",
        # 💰 Revenue by source: GA4 Traffic acquisition by session channel, per app per day (fetch.ga4_source: the
        # newest ga4_final_days + 1 days (at least 5) every hour, the history newest first). Off: nothing of it is read,
        # written or printed; GA4_SOURCE_BUDGET_SEC = its own seconds per build (unset: 0 → the module's BUDGET_SEC)
        "ga4_source": _env("GA4_SOURCE", "false").lower() == "true",
        "ga4_source_budget_sec": _int_env(("GA4_SOURCE_BUDGET_SEC",), 0),
        # 💰 Revenue by source × country / × phone model (the 🌍 Countries and 📱 Devices tabs' Source view):
        # fetch.ga4_source_cty (date × country × channel, one file a month, the newest ga4_final_days + 1 days (at least
        # 5) every 3 hours, the history newest first) and fetch.ga4_source_dev (model × channel over whole windows: 30
        # days, last month, 90 days, all time). Off: nothing of it is read, written or printed; *_BUDGET_SEC = its own
        # seconds per build (unset: 0 → the module's BUDGET_SEC)
        "ga4_source_cty": _env("GA4_SOURCE_CTY", "false").lower() == "true",
        "ga4_source_cty_budget_sec": _int_env(("GA4_SOURCE_CTY_BUDGET_SEC",), 0),
        "ga4_source_dev": _env("GA4_SOURCE_DEV", "false").lower() == "true",
        "ga4_source_dev_budget_sec": _int_env(("GA4_SOURCE_DEV_BUDGET_SEC",), 0),
        # 🆕 First open: GA4 first opens by country × day, every user and Google Ads users (fetch.ga4_newusers: the
        # newest ga4_final_days + 1 days (at least 5) every hour, the history newest first). Off: nothing of it is read,
        # written or printed; GA4_NEWUSERS_BUDGET_SEC = its own seconds per build (unset: 0 → the module's BUDGET_SEC)
        "ga4_newusers": _env("GA4_NEWUSERS", "false").lower() == "true",
        "ga4_newusers_budget_sec": _int_env(("GA4_NEWUSERS_BUDGET_SEC",), 0),
        # 📈 eCPM: GA4 ad revenue and impressions by first session vs returning, per day × ad unit / country
        # (fetch.ga4_nvr: the newest ga4_final_days + 1 days (at least 5) every hour, the history newest first). Off:
        # nothing of it is read, written or printed; GA4_NVR_BUDGET_SEC = its own seconds per build (unset: 0 → the
        # module's BUDGET_SEC)
        "ga4_nvr": _env("GA4_NVR", "false").lower() == "true",
        "ga4_nvr_budget_sec": _int_env(("GA4_NVR_BUDGET_SEC",), 0),
        # 📈 eCPM first session vs returning × country: the ad unit × country split per day for the ad unit / format tables
        # of a picked country (fetch.ga4_nvr_uc: one file a month, the newest ga4_final_days + 1 days (at least 5) every
        # 6 hours, the history newest first). Off: nothing of it is read, written or printed; GA4_NVR_UC_BUDGET_SEC =
        # its own seconds per build
        "ga4_nvr_uc": _env("GA4_NVR_UC", "false").lower() == "true",
        "ga4_nvr_uc_budget_sec": _int_env(("GA4_NVR_UC_BUDGET_SEC",), 0),
        # 📱 Devices: GA4 by phone model × country per install day (fetch.ga4_device: installs, paid, back next day and
        # revenue at 7 / 30 / 90 days, each read once). Off: nothing of it is read, written or printed (the ROI file
        # then has no "dev" block); GA4_DEVICE_BUDGET_SEC = its own seconds per build (unset: 0 → the module's BUDGET_SEC)
        "ga4_device": _env("GA4_DEVICE", "false").lower() == "true",
        "ga4_device_budget_sec": _int_env(("GA4_DEVICE_BUDGET_SEC",), 0),
        # … its history (All time, devices-backfill.yml): GA4_DEVICE_HISTORY on = the job's staged folder
        # (DEVICE_STAGED_DIR) is merged into the store first; off: nothing of it is read (the store as without it)
        "ga4_device_history": _env("GA4_DEVICE_HISTORY", "false").lower() == "true",
        "device_staged_dir": _env("DEVICE_STAGED_DIR", ""),
        # 📈 Day-wise ROI: every day 0 … 30 of each install day's GA4 ad revenue (fetch.ga4_cohort: a one-time backfill
        # from the GA4 history start, the last 35 days every 6 hours). Off: nothing of it is read, written or printed
        "ga4_cohort": _env("GA4_COHORT", "false").lower() == "true",
        "ga4_cohort_budget_sec": _int_env(("GA4_COHORT_BUDGET_SEC",), 150),
        # 🧊 The cohort cube: GA4 ad revenue by activity day × install day × country from the GA4 history start
        # (fetch.ga4_cube: a day folded once into its activity-month file when final (ga4_final_days old), the last 3
        # days every 6 hours, an older day not final yet at most once a day) — the ROI
        # section's 30-day columns past D30 (D60, D90 … up to the app's age). Off: nothing of it is read, written or
        # printed, and the ROI build leaves its store unread (the page's file exactly as without it).
        # GA4_CUBE_BUDGET_SEC = its own seconds per build (no read is started past it)
        "ga4_cube": _env("GA4_CUBE", "false").lower() == "true",
        "ga4_cube_budget_sec": _int_env(("GA4_CUBE_BUDGET_SEC",), 150),
        # ⚖️ Breakeven's returning-session eCPM: GA4 ad revenue + impressions of each install day's users on their days
        # 1, 2, 3, 6 and 13 by country (fetch.ga4_cecpm: one read an activity day, a day folded once into its
        # activity-month file when final (ga4_final_days old, at least 5), the days not final yet read again (the
        # newest every 6 hours, the older at most once a day), the history newest first). Off: nothing of it is read,
        # written or printed; GA4_CECPM_BUDGET_SEC = its own seconds per build (unset: 0 → the module's: more while the
        # history is being read, less after)
        "ga4_cecpm": _env("GA4_CECPM", "false").lower() == "true",
        "ga4_cecpm_budget_sec": _int_env(("GA4_CECPM_BUDGET_SEC",), 0),
        # … its card part (be_ecpm: the eCPM index day 1 = the first session, against the country's benchmark):
        # GA4_CECPM_USE=false = the reads go on, the Breakeven files exactly as without it
        "ga4_cecpm_use": _env("GA4_CECPM_USE", "false").lower() == "true",
        # 🌍 Overview: daily users, new users and who came back on day 1 / 7 / 14 / 30 / 45 / 60 by country (fetch.ga4_retcc:
        # ga4_cecpm's run, every 3 hours). Off: nothing of it is read, written or printed, and the row has no country filter
        "ga4_retcc": _env("GA4_RETCC", "false").lower() == "true",
        "ga4_retcc_budget_sec": _int_env(("GA4_RETCC_BUDGET_SEC",), 0),
        # ⚖️ Breakeven's Google Ads | Organic split (owner, 16 Nov 2026): the cohort cube (fetch.ga4_cube_paid) and the
        # first-session country read (fetch.ga4_nvr_paid) of Google Ads users only — the cube's and ga4_nvr's own reads
        # with GA4's first-user channel in-list, own stores, run after every other GA4 step (the D0 … D30 read below
        # between them). Off: nothing of them is read, written or printed; *_BUDGET_SEC = its own seconds per build
        # (unset: 0 → the module's BUDGET_SEC)
        "ga4_cubep": _env("GA4_CUBEP", "false").lower() == "true",
        "ga4_cubep_budget_sec": _int_env(("GA4_CUBEP_BUDGET_SEC",), 0),
        "ga4_nvrp": _env("GA4_NVRP", "false").lower() == "true",
        "ga4_nvrp_budget_sec": _int_env(("GA4_NVRP_BUDGET_SEC",), 0),
        # … and their D0 … D30 cells (fetch.ga4_cohort_paid: ga4_cohort's own 2-D read with the same in-list, its own
        # store, run before the paid cube) — the source of their All row in roi_build's Google Ads users' pass. Off:
        # nothing of it is read, written or printed, and that row stays the paid cube's country cells summed
        "ga4_cohortp": _env("GA4_COHORTP", "false").lower() == "true",
        "ga4_cohortp_budget_sec": _int_env(("GA4_COHORTP_BUDGET_SEC",), 0),
        # … the Breakeven tab built from them (BE_PAID, with GA4_CUBEP: roi_build's Google Ads users' pass into a build
        # scratch folder, then the tab's Google Ads | Organic views). Off: every file exactly as without it
        "be_paid": _env("BE_PAID", "false").lower() == "true",
        # … its two checks (be_build): the input guard of the Google Ads users' reads (BE_FSQ) and the sanity check of
        # its answers (BE_SAN) — on unless set false; both off: the tab's files exactly as without them
        "be_fsq": switch_on(os.getenv("BE_FSQ")),
        "be_san": switch_on(os.getenv("BE_SAN")),
        # … and round 5's three (be_build, on unless set false; all off: the tab's files exactly as without them): a
        # country's Google Ads users' first-session read on any day — GA4-sampled or more than every user's (BE_FSC,
        # needs BE_FSQ), pack gaps by the share's own fall and the cube ledger's measured loss (BE_GAP), a forecast row's
        # users per install off its benchmark's basis (BE_UPI)
        "be_fsc": switch_on(os.getenv("BE_FSC")),
        "be_gap": switch_on(os.getenv("BE_GAP")),
        "be_upi": switch_on(os.getenv("BE_UPI")),
        # … and the countries table's "ROAS so far" (BE_RSF: each covered country row's real ROAS at its latest lived
        # age against its benchmark's at the same age; off: the rows without it, the page's column "—")
        "be_rsf": switch_on(os.getenv("BE_RSF")),
        # … and the lived re-anchor (BE_LIVED, on unless set false: once a day has a final anchor the shift anchors at its
        # latest cell at least 4 days old; off: the tab's files exactly as without it)
        "be_lived": switch_on(os.getenv("BE_LIVED")),
        # … and the small rows' "data kam" (BE_SMALL, on unless set false: a country row under $5 / 30 new users that
        # day shows "data kam" in place of its curve's breakeven day; off: the tab's files exactly as without it)
        "be_small": switch_on(os.getenv("BE_SMALL")),
        # 🖼️ Screens: GA4 views and ad impressions per screen class per day, every layer (fetch.ga4_screens: the recent
        # days every 3 / 12 hours, the history newest first; runs after every live GA4 step, stricter quota floors —
        # only the Google Ads users' reads above run after it, under the same floors).
        # Off: nothing of it is read, written or printed; GA4_SCREENS_BUDGET_SEC = its own seconds per build (unset: 0 →
        # the module's BUDGET_SEC); SCREENS_STAGED_DIR = the history job's folder in the private clone, merged first
        # (unset: no merge)
        "ga4_screens": _env("GA4_SCREENS", "false").lower() == "true",
        "ga4_screens_budget_sec": _int_env(("GA4_SCREENS_BUDGET_SEC",), 0),
        "screens_staged_dir": _env("SCREENS_STAGED_DIR", ""),
        # 📈 ROI in the Install value tab (roi_<key>.json.gz + roi.json.gz): day-wise ROI, countries keep / cut,
        # lifetime P/L — off: no file, no pointer (the tab exactly as before)
        "roi_tab": _env("ROI_TAB", "true").lower() == "true",
        # 🔢 AdMob by app version (fetch.admob_version: the mediation report by APP_VERSION_NAME, the last 4 report days
        # every run + the history newest first; version_build: ver_<key>*.json.gz + dashboard["ver"]). VERSION_FETCH=false
        # turns it off without a code push (no AdMob call, its site files and pointer removed; data/version/ kept);
        # VERSION_FILL_DAYS = older report days filled per run and account (unset: 0 → the module's FILL_DAYS; at most 90),
        # VERSION_FILL_BUDGET_SEC = the fill requests' seconds per run (unset: 0 → the module's FILL_BUDGET_SEC, 150)
        "version_fetch": switch_on(os.getenv("VERSION_FETCH")),
        "version_fill_days": _int_env(("VERSION_FILL_DAYS",), 0),
        "version_fill_budget_sec": _int_env(("VERSION_FILL_BUDGET_SEC",), 0),
    }


def _int_env(names, default):
    """The first of `names` set to an integer (else `default`) — a bad value never breaks the build."""
    for n in names:
        v = _env(n)
        if v:
            try:
                return int(v)
            except ValueError:
                pass
    return default


def load_accounts(path: str = "config/accounts.yaml") -> list:
    if not os.path.exists(path):
        return [{"account_id": "pub-mock", "label": "Mock", "refresh_token": None}]
    import yaml
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    return data.get("accounts", [])
