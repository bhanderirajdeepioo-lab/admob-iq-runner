"""💰 Revenue by source — whose money sits in the Direct row (owner, 12 Dec 2026: "haan direct me google ads vala alag
dikhao").

GA4 gives a session without a channel of its own the user's last known one, for the property's lookback window (90 days
by default); after it the same user's sessions are "Direct". So Direct holds the older users Google Ads brought, and only
the user's FIRST channel (firstUserDefaultChannelGroup: ga4_paid.CHANNEL / PAID) tells them apart.

ONE read shape: ga4_source's own (date × channel → sessions, activeUsers, totalAdRevenue, totalRevenue) with the
FIRST-USER channel, held to the sessions whose channel is Direct: a day's rows add up to ga4_source's Direct row.
Measured on every app before this was built (27 apps, 13,652 app-days): no final day off by more than $1, but one date
GA4 added to after ga4_source's last read of it (ga4_source.AGAIN reads such a day again).

The SAME code as ga4_source: MOD is a second instance of it (ga4_paid.instance) with its own folder, dimension, client
and label; its window, hourly refresh, history and store format hold here:
    data/ga4_source_direct/<key>.json.gz  … "days": {YYYY-MM-DD: {FIRST channel: [sessions, activeUsers, totalAdRevenue,
                                          totalRevenue]}}
Cost: ~5 tokens a call, one call an app an hour. A stuck app (ga4_paid.streak) is said on the health banner. Switched by
GA4_SOURCE, as ga4_source. Never raises; never prints.
"""
import time
from datetime import datetime, timezone

from . import ga4
from . import ga4_firstopen as gf
from . import ga4_paid
from . import ga4_source

CHANNEL = "Direct"


class App(gf.App):
    """ga4_firstopen.App whose every report is held to the Direct sessions."""

    def report(self, body, event=None, events=None, extra=None):
        return super().report(body, event, events, list(extra or []) + [ga4._in_list(ga4_source.DIM, (CHANNEL,))])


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
