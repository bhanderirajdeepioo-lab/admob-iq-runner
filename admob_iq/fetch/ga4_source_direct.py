"""💰 Revenue by source — whose money sits in Direct (owner, 12 Dec 2026: "haan direct me google ads vala alag dikhao").

GA4 keeps a user's last known channel on their sessions for the property's lookback window (90 days by default); after it
the same user's sessions are "Direct". So Direct holds the older users Google Ads brought, and only the user's FIRST
channel (firstUserDefaultChannelGroup) tells them apart.

ONE read shape: ga4_source's own (date × channel → sessions, activeUsers, totalAdRevenue, totalRevenue) with the channel
being the FIRST-USER one and every read held to the sessions whose channel is Direct. The day's rows add up to ga4_source's
own Direct row — source_build checks that before it shows the split.

The SAME code as ga4_source: MOD is a second instance of it (ga4_paid.instance) with its own folder, dimension, client
and label — its recent window, hourly refresh, history newest first and store format hold here:
    data/ga4_source_direct/<key>.json.gz  … "days": {YYYY-MM-DD: {FIRST channel: [sessions, activeUsers, totalAdRevenue,
                                          totalRevenue]}}
Quota: Screens' stricter floors (ga4_paid.App), run after Screens: it takes only what the live steps leave. A stuck app
(ga4_paid.streak) is said on the health banner. Switched by GA4_SOURCE, as ga4_source. Never raises; never prints.
"""
import time
from datetime import datetime, timezone

from . import ga4
from . import ga4_paid
from . import ga4_source

CHANNEL = "Direct"


class App(ga4_paid.App):
    """ga4_paid.App (its quota floors) held to Direct sessions instead of Google Ads users."""

    def only(self):
        return ga4._in_list(ga4_source.DIM, (CHANNEL,))


MOD = ga4_paid.instance(ga4_source, "admob_iq.fetch._ga4_source_direct_impl", DIR="ga4_source_direct",
                        DIM=ga4_paid.CHANNEL, APP=App, NAME="ga4 source direct")


def refresh_all(cfg, data_dir, apps, now=None, clock=None, budget=None):
    """ga4_source's run on this store, then the stuck rule → ga4_source's status (+ counts "stuck")."""
    now = now or datetime.now(timezone.utc)
    return ga4_paid.streak(MOD, data_dir, MOD.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                          budget=budget or MOD.BUDGET_SEC), now)


def log_line(status):
    """The build log's ONE line for this step — counts only."""
    return MOD.log_line(status)
