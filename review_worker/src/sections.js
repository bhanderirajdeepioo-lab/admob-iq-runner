// GENERATED from sections.json by python -m admob_iq.sections --write-js — do not edit
export const REG = {
 "v": 1,
 "shared": {
  "tabs": [
   "overview",
   "placements",
   "reportcard",
   "appdetail",
   "datewise",
   "ecpm",
   "movers",
   "alerts",
   "settings"
  ],
  "keys": [
   "accounts",
   "alerts",
   "app_icons",
   "app_store_ids",
   "apps",
   "apps_catalog",
   "build_faults",
   "countries_daily",
   "cty_to",
   "currency",
   "data_quality",
   "ecpm_intraday",
   "empty",
   "full_at",
   "fx_month",
   "generated_at",
   "is_demo",
   "known_accounts",
   "kpis",
   "kpis_by_range",
   "latest_complete",
   "movers",
   "notify",
   "placements",
   "report_tz",
   "report_tz_label",
   "revenue_trend",
   "today_date",
   "usd_inr"
  ],
  "files": [
   "index.html",
   "sec/_core.json.gz",
   "manifest.webmanifest",
   "robots.txt",
   "icon-180.png",
   "icon-192.png",
   "icon-512.png",
   "selected_apps.json",
   "account_names.json",
   "app_names.json",
   "adunit_country_daily.json.gz"
  ],
  "prefixes": [
   "cty_"
  ],
  "api": [
   "/api/me",
   "/api/config/status",
   "/api/connect/"
  ]
 },
 "owner_only": {
  "api": [
   "/api/admin/",
   "/api/config/save",
   "/api/levels",
   "/api/review/",
   "/api/marks",
   "/api/runner/",
   "/api/team/",
   "/api/checks"
  ],
  "files": [
   "dashboard.json.gz",
   "dashboard_new.json.gz",
   "_accounts.json",
   "_apps.json"
  ],
  "prefixes": [
   "dashboard_old_",
   "team/",
   "check_"
  ]
 },
 "sections": [
  {
   "id": "review",
   "label": "Daily Review",
   "tabs": [
    "review",
    "hubrv"
   ],
   "keys": [],
   "files": [],
   "prefixes": [
    "review/"
   ],
   "api": [],
   "needs": [
    "uninstall",
    "active",
    "value",
    "roas",
    "mediation",
    "deductions",
    "health",
    "cpx",
    "baseline"
   ]
  },
  {
   "id": "mediation",
   "label": "Mediation",
   "tabs": [
    "mediation",
    "bidreq"
   ],
   "keys": [
    "mediation",
    "bqu",
    "bqu_sum",
    "ver"
   ],
   "files": [
    "mediation_daily.json"
   ],
   "prefixes": [
    "bqu_",
    "ver_"
   ],
   "api": [],
   "needs": []
  },
  {
   "id": "deductions",
   "label": "Deductions",
   "tabs": [
    "deductions"
   ],
   "keys": [
    "deductions"
   ],
   "files": [
    "deductions_daily.json"
   ],
   "prefixes": [],
   "api": [],
   "needs": [],
   "strip": [
    {
     "key": "placements",
     "list": "",
     "id": "id",
     "fields": [
      "deduction_pct",
      "cause",
      "cause_text"
     ],
     "when": null
    }
   ]
  },
  {
   "id": "baseline",
   "label": "Baseline",
   "tabs": [
    "baseline"
   ],
   "keys": [
    "has_baseline",
    "baseline",
    "range_alerts"
   ],
   "files": [
    "baseline.json",
    "baseline_geo.json.gz",
    "baseline_daily.json.gz",
    "baseline_daily_old.json.gz",
    "approved_ranges.json"
   ],
   "prefixes": [],
   "api": [],
   "needs": []
  },
  {
   "id": "countries",
   "label": "Country Strategy",
   "tabs": [
    "countries"
   ],
   "keys": [
    "countries",
    "countries_by_app",
    "country_tier",
    "country_window"
   ],
   "files": [],
   "prefixes": [],
   "api": [],
   "needs": []
  },
  {
   "id": "roas",
   "label": "Marketing ROAS",
   "tabs": [
    "roas"
   ],
   "keys": [
    "roas"
   ],
   "files": [],
   "prefixes": [],
   "api": [],
   "needs": []
  },
  {
   "id": "cpx",
   "label": "CPI vs eCPM",
   "tabs": [
    "cpx"
   ],
   "keys": [
    "cpi",
    "be"
   ],
   "files": [
    "cpi.json.gz"
   ],
   "prefixes": [
    "cpi_",
    "be_"
   ],
   "api": [],
   "needs": [
    "roas",
    "active",
    "value",
    "nvr"
   ]
  },
  {
   "id": "value",
   "label": "Install value",
   "tabs": [
    "value"
   ],
   "keys": [
    "value",
    "roi",
    "source"
   ],
   "files": [
    "roi.json.gz",
    "source.json.gz"
   ],
   "prefixes": [
    "value_",
    "roi_",
    "source_"
   ],
   "api": [],
   "needs": [
    "roas",
    "uninstall",
    "active"
   ]
  },
  {
   "id": "active",
   "label": "Active users",
   "tabs": [
    "active"
   ],
   "keys": [
    "active"
   ],
   "files": [],
   "prefixes": [
    "active_"
   ],
   "api": [],
   "needs": [
    "uninstall",
    "value"
   ]
  },
  {
   "id": "uninstall",
   "label": "Uninstall",
   "tabs": [
    "uninstall"
   ],
   "keys": [
    "uninstall"
   ],
   "files": [
    "uninstall.json.gz"
   ],
   "prefixes": [
    "uninstall_",
    "impact_any_"
   ],
   "api": [],
   "needs": [
    "active",
    "value"
   ]
  },
  {
   "id": "audience",
   "label": "Audience",
   "tabs": [
    "audience"
   ],
   "keys": [
    "audience"
   ],
   "files": [
    "audience.json.gz"
   ],
   "prefixes": [],
   "api": [],
   "needs": [
    "active",
    "uninstall"
   ]
  },
  {
   "id": "firstopen",
   "label": "First open",
   "tabs": [
    "firstopen"
   ],
   "keys": [
    "firstopen"
   ],
   "files": [
    "firstopen.json.gz"
   ],
   "prefixes": [
    "firstopen_"
   ],
   "api": [],
   "needs": []
  },
  {
   "id": "scr",
   "label": "Screens",
   "tabs": [
    "scr"
   ],
   "keys": [
    "scr"
   ],
   "files": [],
   "prefixes": [
    "scr_"
   ],
   "api": [],
   "needs": []
  },
  {
   "id": "nvr",
   "label": "eCPM: first session vs returning",
   "tabs": [],
   "keys": [
    "nvr"
   ],
   "files": [],
   "prefixes": [
    "nvr_"
   ],
   "api": [],
   "needs": []
  },
  {
   "id": "reco",
   "label": "Recommendations",
   "tabs": [
    "reco"
   ],
   "keys": [
    "recommendations"
   ],
   "files": [],
   "prefixes": [],
   "api": [],
   "needs": [
    "deductions"
   ]
  },
  {
   "id": "health",
   "label": "Account Health",
   "tabs": [
    "health"
   ],
   "keys": [
    "account_health"
   ],
   "files": [],
   "prefixes": [],
   "api": [],
   "needs": [
    "deductions"
   ]
  }
 ],
 "team": [
  {
   "id": "firstopen",
   "label": "First open",
   "money": null,
   "prefixes": [
    "firstopen_cc_",
    "firstopen_ads_"
   ]
  }
 ],
 "connect": {
  "admob": {
   "label": "AdMob",
   "scopes": [
    "https://www.googleapis.com/auth/admob.readonly"
   ]
  },
  "ga4": {
   "label": "Firebase + GA4",
   "scopes": [
    "https://www.googleapis.com/auth/analytics.readonly"
   ]
  },
  "ads": {
   "label": "Google Ads",
   "scopes": [
    "https://www.googleapis.com/auth/adwords"
   ],
   "section": "roas"
  }
 }
};
