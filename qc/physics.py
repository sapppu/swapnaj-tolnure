"""Physics checks (tier 1).

- rh_pct above the physical limit -> exclude until it returns to range
Optional, cut first if time runs short: pressure sanity against elevation.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .evidence import Flag
from .load import Station
from .rules import RULES


def run(stations: list[Station]) -> list[Flag]:
    """Return flags for every station."""
    flags: list[Flag] = []
    for st in stations:
        if not st.times:
            continue
        flags += _rh_over_limit(st)
    return flags


def _fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


def _rh_over_limit(st: Station) -> list[Flag]:
    """One window per saturation episode.

    The sensor reads above the physical limit; dips back under it for a short
    while do not end the episode -- only a sustained return does. Otherwise an
    intermittently-saturating sensor would be cut off at its first dip and the
    rest of the fault would look like new data.
    """
    rule = RULES["physics"]
    limit = rule["rh_max"]
    values = st.values.get("rh_pct")
    if not values:
        return []
    over = [(t, v) for t, v in zip(st.times, values) if v is not None and v > limit]
    if not over:
        return []
    sustained = timedelta(hours=rule["rh_return_hours"])
    peak = max(v for _, v in over)
    flags: list[Flag] = []
    start = prev = over[0][0]
    count = 1

    def close(end: datetime) -> Flag:
        return Flag(
            station_id=st.station_id, channel="rh_pct", start=start, end=end,
            issue="out_of_range", action="exclude",
            note=(f"{count} sample(s) above {limit:g} pct, peak {peak:g} pct "
                  f"({_fmt(start)} to {_fmt(end)})"),
        )

    for t, _ in over[1:]:
        if t - prev < sustained:            # same episode; dips under the limit are inside it
            count += 1
        else:
            flags.append(close(prev))
            start, count = t, 1
        prev = t
    flags.append(close(prev))
    return flags
