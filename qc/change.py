"""Shared change-point helpers, built on daily-median levels.

A level only counts as changed when the daily medians move decisively and the
new level persists; anything else is weather wandering. Both the persistence
checks and the cross-station agreement checks use these.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta
from statistics import median
from typing import Optional, Sequence


def mad(xs: Sequence[float]) -> float:
    m = median(xs)
    return median(abs(x - m) for x in xs)


def daily_medians(times, values, min_per_day: int):
    """(days, daily medians) for every UTC day with at least min_per_day values."""
    per_day: dict = {}
    for t, v in zip(times, values):
        if v is not None:
            per_day.setdefault(t.replace(hour=0, minute=0, second=0, microsecond=0), []).append(v)
    days = sorted(d for d, vals in per_day.items() if len(vals) >= min_per_day)
    return days, [median(per_day[d]) for d in days]


def boundaries(days, meds, mult: float, verify_days: int) -> list[int]:
    """Indices j where the daily median level changes, verified to persist.

    Two conditions, both required: the day-to-day median change AT the boundary
    itself clears the noise band (a later boundary whose 'post' window merely
    contains an earlier change does not fire), and the level measured over the
    following days differs from the days before it by the same amount (the
    shift persisted). The largest change in a firing cluster is the boundary.
    """
    if len(days) < 2 * verify_days + 2:
        return []
    changes = [b - a for a, b in zip(meds, meds[1:])]
    sigma = 1.4826 * mad(changes)
    if sigma == 0:                           # flat record whose only change is the step itself
        sigma = 0.05 * max((abs(c) for c in changes), default=0.0)
        if sigma == 0:
            return []
    firing = []
    for j in range(len(days) - 1):
        pre = meds[max(0, j - verify_days):j + 1]
        post = meds[j + 1:min(len(days), j + 1 + verify_days)]
        if len(post) < verify_days:
            continue                         # no room to verify persistence
        shift = median(post) - median(pre)
        immediate = meds[j + 1] - meds[j]
        if abs(shift) > mult * sigma and abs(immediate) > mult * sigma \
                and (shift > 0) == (immediate > 0):
            firing.append((abs(immediate), j))
    firing.sort(key=lambda x: x[1])
    merged: list[tuple[float, int]] = []
    for size, j in firing:
        if merged and j - merged[-1][1] <= verify_days:
            if size > merged[-1][0]:
                merged[-1] = (size, j)
            continue
        merged.append((size, j))
    return [j for _size, j in merged]


def localise(times, values, days, boundary: int) -> Optional[int]:
    """Row index of the sharpest single-sample jump inside the two boundary days,
    or None when the range has no usable pairs."""
    lo, hi = days[boundary], days[boundary + 1].replace(hour=23, minute=50)
    jumps = [(abs((values[i] or 0) - (values[i - 1] or 0)), i)
             for i in range(1, len(times))
             if lo <= times[i] <= hi and values[i] is not None and values[i - 1] is not None]
    if not jumps:
        return None
    return max(jumps)[1]


def break_band(days, j: int) -> tuple:
    """(lo_time, hi_time) searched for a level transition between two daily levels."""
    lo, hi = days[j], days[j + 1].replace(hour=23, minute=50)
    return lo, hi


def network_mean(stations, exclude_id: str, ch: str, stamps,
                 known: Sequence = ()) -> list[Optional[float]]:
    """Mean of the other stations' values at each of `stamps` (leave-one-out).

    A mean, not a median: raw values of different sites differ so widely that a
    single station's step can flip which one carries the median, dragging the
    whole network reference with it. Against a mean one peer's step moves
    everyone else's residual by only step/(n-1). Samples an earlier stage
    excluded are left out of the reference.
    """
    by_ts: dict[datetime, list[float]] = {}
    for other in stations:
        if other.station_id == exclude_id or ch not in other.values:
            continue
        for i, (t, v) in enumerate(zip(other.times, other.values[ch])):
            if v is not None and not flagged(other, i, ch, known):
                by_ts.setdefault(t, []).append(v)
    return [statistics.mean(by_ts[t]) if len(by_ts.get(t, ())) >= 3 else None for t in stamps]


def network_median(stations, exclude_id: str, ch: str, stamps,
                   known: Sequence = (), min_peers: int = 3) -> list[Optional[float]]:
    """Median of the other stations' values at each of `stamps` (leave-one-out).

    A median is the right reference for a slowly varying channel such as
    temperature: static site offsets cancel in a regression slope, and a median
    is not dragged by one peer's odd sample. A mean is used for the change
    detectors, where one peer's step must not flip the reference.
    """
    by_ts: dict[datetime, list[float]] = {}
    for other in stations:
        if other.station_id == exclude_id or ch not in other.values:
            continue
        for i, (t, v) in enumerate(zip(other.times, other.values[ch])):
            if v is not None and not flagged(other, i, ch, known):
                by_ts.setdefault(t, []).append(v)
    return [median(by_ts[t]) if len(by_ts.get(t, ())) >= min_peers else None
            for t in stamps]


def flagged(st, i: int, ch: str, known: Sequence = (),
            actions: Sequence[str] = ("exclude",)) -> bool:
    """True when sample `i` of `st` is covered by an earlier flag of `ch`.

    Both the corrected stamp and the logger's original stamp are checked: the
    working copy can shift a sample by hours, while a flag is always written in
    the stamps the logger actually recorded.
    """
    if not known:
        return False
    t = st.times[i]
    try:
        original = st.orig(i)
    except AttributeError:
        original = t
    for f in known:
        if f.station_id != st.station_id or f.action not in actions:
            continue
        if f.channel not in (ch, "all"):
            continue
        if f.start <= t <= f.end or f.start <= original <= f.end:
            return True
    return False



def sustained_boundaries(days, meds, mult: float, verify_days: int, floor: float) -> list[int]:
    """Indices j where the level over the following days differs from the days
    before it by mult x noise (or the absolute floor, whichever is larger).

    Unlike `boundaries`, this needs no sharp single-day jump: a gauge that stops
    catching rain shows up as a deficit that grows over several days while the
    network gets wet — a ramp, not a step. Clusters of adjacent firing
    boundaries collapse to their first member (the start of the change).
    """
    if len(days) < 2 * verify_days + 2:
        return []
    changes = [b - a for a, b in zip(meds, meds[1:])]
    sigma = max(1.4826 * mad(changes), floor)
    firing = []
    for j in range(len(days) - 1):
        pre = meds[max(0, j - verify_days):j + 1]
        post = meds[j + 1:min(len(days), j + 1 + verify_days)]
        if len(post) < verify_days:
            continue
        shift = median(post) - median(pre)
        if abs(shift) > mult * sigma:
            if firing and j - firing[-1] <= verify_days:
                continue                     # still the same change
            firing.append(j)
    return firing


def factor_boundaries(days, meds, verify_days: int, min_factor: float) -> list[int]:
    """Indices where the sustained level changes by a multiplicative factor.

    A units/scale error is a ratio, not an additive shift: a x2.5 channel changes
    a ratio of 0.9 by 1.35, which can sit below an additive MAD threshold even
    when every one of the next three days agrees.  This test asks the scale
    question directly and still requires the new level to persist.
    """
    if len(days) < 2 * verify_days + 2:
        return []
    firing: list[tuple[int, float]] = []
    for j in range(len(days) - 1):
        pre = meds[max(0, j - verify_days):j + 1]
        post = meds[j + 1:min(len(days), j + 1 + verify_days)]
        if len(pre) < 2 or len(post) < verify_days:
            continue
        a, b = median(pre), median(post)
        if a <= 0 or b <= 0:
            continue
        factor = max(a / b, b / a)
        if factor < min_factor:
            continue
        firing.append((j, factor))
    # In a ramp the first crossing is not the best boundary: its post window
    # still contains old-level days.  Keep the strongest crossing in the cluster
    # so localisation searches around the settled new level.
    best: list[tuple[int, float]] = []
    for j, factor in firing:
        if best and j - best[-1][0] <= verify_days:
            if factor > best[-1][1]:
                best[-1] = (j, factor)
        else:
            best.append((j, factor))
    return [j for j, _factor in best]


def drop_reference_leak(events, n_stations=0):
    """A step detected in one station tilts the network reference for the others.

    Events that land at (nearly) the same instant on many stations are one
    network event: if every station moved the same way, nothing is flagged; if
    one station moved by ~(n-1)x the others and in the opposite direction, that
    one is the fault and the rest are its echo, which are dropped.
    """
    tol = timedelta(hours=1)
    by_ch: dict[str, list] = {}
    for e in events:
        by_ch.setdefault(e[1], []).append(e)
    keep = set()
    for ch, group in by_ch.items():
        group.sort(key=lambda e: e[2])
        clusters: list[list] = []
        for e in group:
            if clusters and e[2] - clusters[-1][-1][2] <= tol:
                clusters[-1].append(e)
            else:
                clusters.append([e])
        for cl in clusters:
            if len(cl) == 1:
                keep.add(cl[0])
                continue
            signs = {e[3] > 0 for e in cl}
            if len(signs) == 1:
                continue                     # the whole network moved together
            big = max(cl, key=lambda e: abs(e[3]))
            rest = sum(abs(e[3]) for e in cl if e is not big)
            if abs(big[3]) >= 0.5 * rest and (big[3] > 0) != all(e[3] > 0 for e in cl if e is not big):
                keep.add(big)                # one mover, the others are its echo
            else:
                for e in cl:                 # genuinely independent faults
                    keep.add(e)
    return [e for e in events if e in keep]


