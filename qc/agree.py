"""Cross-station agreement: wind scale and rain divergence (tier 2), plus
temperature-vs-sunlight slope changes and common-mode keeps (tier 3).

Nothing here thresholds an absolute residual. Every check compares a station
with its own earlier behaviour: the wind ratio vs the ratio it used to show,
the cumulative-rain error vs the error it used to sit at. A healthy site can
differ from the network for its whole life; only a *change* against its own
baseline is a fault. Windows are reported in the stamps the station actually
logged (Station.orig), on the corrected working copy's values.
"""
from __future__ import annotations

import math
from datetime import timedelta
from statistics import mean, median

from .change import break_band, daily_medians, drop_reference_leak, factor_boundaries, \
    flagged, localise, mad, network_mean, network_median, sustained_boundaries
from .evidence import TS_OUT, Flag
from .load import Station
from .rules import RULES


def run(stations: list[Station], known: list = None) -> list[Flag]:
    stations = [st for st in stations if st.times]
    rule = RULES["agreement"]
    known = list(known or ())
    ends: dict = {}
    raw = []                                 # (sid, ch, t, size) for the leak filter
    payload: dict = {}
    for st in stations:
        raw += _wind_events(st, stations, rule, payload, known)
        raw += _rain_events(st, stations, rule, payload, known)
        ends[st.station_id] = max(st.orig(i) for i in range(len(st.times)))
    kept = drop_reference_leak(raw)          # one sensor's step tilts the others' reference
    kept = [e for e in kept if (e[0], e[1], e[2]) in payload]
    flags = _assemble(kept, payload, ends)
    for st in stations:
        flags += _solar_bias(st, stations, rule, known)
    flags += _common_mode_keeps(stations, rule, known, flags)
    return flags


def _fmt(t) -> str:
    return t.strftime(TS_OUT)


# ------------------------------------------------------------------ wind scale
def _wind_events(st, stations, rule, payload, known=()):
    ch = "wind_kmh"
    vals = st.values.get(ch)
    if not vals:
        return []
    ref = network_mean(stations, st.station_id, ch, st.times, known=known)
    ratio = [(v / r if (v is not None and r is not None and r >= rule["wind_min_neighbour_kmh"])
              else None)
             for v, r in zip(vals, ref)]
    days, meds = _daily_sum_ratio(st.times, vals, ref, rule["wind_min_neighbour_kmh"])
    events = []
    candidates = sustained_boundaries(days, meds, rule["wind_mult"], rule["wind_verify_days"],
                                      rule["wind_ratio_floor"])
    candidates += factor_boundaries(days, meds, rule["wind_verify_days"],
                                    rule["wind_scale_factor"])
    # the two tests can find the same change one day apart; keep one boundary
    merged: list[int] = []
    for j in sorted(set(candidates)):
        if merged and j - merged[-1] <= rule["wind_verify_days"]:
            continue
        merged.append(j)
    for j in merged:
        ic = localise(st.times, ratio, days, j)
        if ic is None:
            continue
        cut = next(k for k, t in enumerate(st.times) if t >= days[j])
        pre0 = [x for x in ratio[:cut] if x is not None]
        post0 = [x for x in ratio[ic:] if x is not None]
        if not pre0 or not post0:
            continue
        bins = _speed_bins(stations, st, rule, st.times[ic], known)
        if bins is None:
            continue                         # ratio varies with speed: not a scale fault
        spread, n_bins = bins
        start_i, first_post_i = _break_rows(
            st, ratio, days, j, ic, median(pre0), median(post0))
        # measure the two stable levels, not the transition: pre before the
        # first wrong row, post after the change has fully arrived
        pre = [x for x in ratio[:start_i] if x is not None]
        post = [x for x in ratio[first_post_i:] if x is not None]
        pre_r, post_r = median(pre or pre0), median(post or post0)
        pre_s = _ratio_of_sums(vals, ref, 0, start_i, rule["wind_min_neighbour_kmh"])
        post_s = _ratio_of_sums(vals, ref, first_post_i, len(vals),
                                rule["wind_min_neighbour_kmh"])
        if pre_s is None or post_s is None:
            continue
        size = pre_s - post_s                # sign: ratio fell -> the mover is negative
        key = (st.station_id, ch, st.orig(start_i))
        payload[key] = ("scale_error", (pre_s, post_s, pre_r, post_r, spread, n_bins,
                                        st.orig(first_post_i), size))
        events.append((st.station_id, ch, st.orig(start_i), size))
    return events


def _ratio_of_sums(vals, ref, lo, hi, min_ref):
    """Ratio of summed station wind to summed neighbour wind over rows [lo, hi)."""
    station_sum = ref_sum = 0.0
    for i in range(lo, hi):
        v, r = vals[i], ref[i]
        if v is None or r is None or r < min_ref:
            continue
        station_sum += v
        ref_sum += r
    return station_sum / ref_sum if ref_sum else None


def _daily_sum_ratio(times, vals, ref, min_ref):
    """(days, daily ratio of summed wind to summed network wind).

    Sums, not ratio medians: a scale fault shows in the daily sums cleanly and
    the ratio of sums is stable enough to change-point on, while a median of
    per-row ratios wanders with the day's wind distribution.
    """
    per_day: dict = {}
    for t, v, r in zip(times, vals, ref):
        if v is None or r is None or r < min_ref:
            continue
        key = t.replace(hour=0, minute=0, second=0, microsecond=0)
        per_day.setdefault(key, [0.0, 0.0])
        per_day[key][0] += v
        per_day[key][1] += r
    days = sorted(d for d, s in per_day.items() if s[1] > 0)
    return days, [s[0] / s[1] for d, s in sorted(per_day.items())]


def _speed_bins(stations, st, rule, t_break, known=()):
    """(spread, n_bins) of the post-break ratio across neighbour-speed bins, or None.

    Constant across bins means a scale (unit) error, which a factor correction
    can fix; varying with speed means a stuck or stalled anemometer, which it
    cannot, so nothing is flagged.
    """
    ch = "wind_kmh"
    ref = network_mean(stations, st.station_id, ch, st.times, known=known)
    vals, times = st.values[ch], st.times
    n_bins = rule["wind_ratio_bins"]
    width = 30.0 / n_bins
    binned: dict[int, list[float]] = {}
    for i, t in enumerate(times):
        if t <= t_break or vals[i] is None or ref[i] is None or ref[i] < rule["wind_min_neighbour_kmh"]:
            continue
        b = min(int(ref[i] / width), n_bins - 1)
        binned.setdefault(b, []).append(vals[i] / ref[i])
    medians = [median(v) for v in binned.values() if len(v) >= rule["wind_min_bin_count"]]
    if not medians:
        return None
    spread = max(medians) - min(medians)
    centre = median(medians)
    relative = spread / abs(centre) if centre else float("inf")
    if spread > rule["wind_bin_tolerance"] and relative > rule["wind_bin_rel_tolerance"]:
        return None
    return spread, len(medians)


def _break_rows(st, ratio, days, j, ic, pre_r, post_r):
    """(first wrong row, row where the change has fully arrived).

    The transition is the cheapest two-sided split of the row sequence inside
    the boundary-day pair: before it the row ratios sit at the old level,
    after it at the new level, and the split position is where the total
    absolute distance to the two levels is smallest (a robust changepoint
    fit). When several nearby splits are nearly as good the change time is
    uncertain, and the honest answer is the range between them.
    """
    lo, hi = break_band(days, j)
    guard = min(len(days) - 1, j + 2)
    if guard > j + 1:
        hi = days[guard].replace(hour=23, minute=50)
    seq = [(i, r) for i, (t, r) in enumerate(zip(st.times, ratio)) if lo <= t <= hi and r is not None]
    if len(seq) < 6:
        return ic, ic
    # level-anchored fit: the sides are the measured pre/post ratios, so a band
    # whose edge sits exactly on the change still localises it
    costs = []
    for k in range(2, len(seq) - 3):
        cost = (sum(abs(r - pre_r) for _i, r in seq[:k])
                + sum(abs(r - post_r) for _i, r in seq[k:]))
        costs.append((cost, k))
    floor_cost = min(c for c, _k in costs)
    near = sorted(k for c, k in costs if c <= floor_cost * 1.05 + 1e-9)
    # keep the contiguous run that contains the minimum
    run = [near[0]]
    for k in near[1:]:
        if k - run[-1] <= 2:
            run.append(k)
        else:
            break
    lo_k, hi_k = run[0], run[-1]
    # trim: the true start of the change is the first row on the new side
    return seq[lo_k][0], seq[hi_k][0]


# ---------------------------------------------------------------------- rain
def _rain_events(st, stations, rule, payload, known=()):
    ch = "rain_mm"
    vals = st.values.get(ch)
    if not vals:
        return []
    cum = 0.0
    cums = []
    for v in vals:
        if v is not None:
            cum += v
        cums.append(cum if v is not None else None)
    ref = _peer_cumulative(stations, st.station_id, ch, st.times, known)
    err = [(a - b if (a is not None and b is not None) else None) for a, b in zip(cums, ref)]
    days, meds = daily_medians(st.times, err, rule["rain_min_per_day"])
    events = []
    for j in sustained_boundaries(days, meds, rule["rain_mult"], rule["rain_verify_days"],
                                  rule["rain_floor_mm"]):
        ic = localise(st.times, err, days, j)
        if ic is None:
            continue
        j0 = max(0, j - rule["rain_verify_days"])
        pre = [x for i, x in enumerate(err) if x is not None
               and days[j0] <= st.times[i] < days[j]]
        span_end = days[min(j + 1 + rule["rain_verify_days"], len(days) - 1)]
        post = [x for i, x in enumerate(err) if x is not None
                and days[j + 1] <= st.times[i] < span_end]
        if not pre or not post:
            continue
        size = median(post) - median(pre)
        if size >= 0:
            continue                         # station gaining rain vs network: not a dry window
        # structural conditions: the station recorded no rain while the deficit
        # grew past the limit -- a natural spell recovers, a blocked gauge cannot.
        own_after = sum(v for t, v in zip(st.times, vals)
                        if days[j + 1] <= t < span_end and v is not None and v > 0)
        if own_after > 0:
            continue                         # it rained: not mechanically blocked
        err_end = next((x for x in reversed(post)), 0)
        if abs(err_end) <= rule["rain_divergence_mm"]:
            continue                         # deficit inside the limit: leave it alone
        wet_before = next((i for i in range(ic - 1, -1, -1)
                           if vals[i] is not None and vals[i] > 0), None)
        if wet_before is None:
            continue                         # no wet sample to anchor the window on
        wet_after = next((i for i in range(ic, len(vals))
                          if vals[i] is not None and vals[i] > 0), None)
        end_i = (wet_after - 1) if wet_after is not None else len(vals) - 1
        # wet_before is the last real tip: the exclusion starts on the next row,
        # otherwise the flag throws away one genuine 0.2 mm tip.
        start_i = wet_before + 1
        if end_i < start_i:
            end_i = start_i
        burst, burst_at, burst_n, burst_end = _burst(st, wet_after)
        dry_n = (wet_after - start_i) if wet_after is not None else end_i - start_i + 1
        note = (f"cumulative rain falls {abs(size):.1f} mm behind the network median from "
                f"{_fmt(st.orig(start_i))}; {dry_n} dry sample(s)")
        if burst is not None and burst >= rule["rain_burst_mm"]:
            end_i = burst_end
            note += (f"; a {burst:.1f} mm burst over ~{burst_n} samples follows at "
                     f"{_fmt(st.orig(burst_at))} and is included in this exclusion: the "
                     f"total is real rain, the timing is lost")
        elif burst is not None:
            note += (f"; a {burst:.1f} mm burst over ~{burst_n} samples follows at "
                     f"{_fmt(st.orig(burst_at))} and stays outside the exclusion")
        key = (st.station_id, ch, st.orig(start_i))
        payload[key] = ("dry_window", note, st.orig(end_i))
        events.append((st.station_id, ch, st.orig(start_i), size))
    return events


def _peer_cumulative(stations, exclude_id: str, ch: str, stamps, known=()) -> list:
    """Median of the other stations' RAIN CUMULATIVE totals at each timestamp.

    The raw rows say almost nothing (gauge tips are sparse); the cumulative
    curves do. A median, so one chronically generous site does not tilt the
    reference; the comparison is against what the network as a whole measured.
    Samples an earlier stage excluded are left out rather than carried forward.
    """
    cums: list[dict] = []
    for other in stations:
        if other.station_id == exclude_id or ch not in other.values:
            continue
        total = 0.0
        d = {}
        for i, (t, v) in enumerate(zip(other.times, other.values[ch])):
            if v is None or flagged(other, i, ch, known):
                continue
            total += v
            d[t] = total
        cums.append(d)
    out = []
    for t in stamps:
        vals = [d[t] for d in cums if t in d]
        out.append(median(vals) if len(vals) >= 3 else None)
    return out


def _burst(st, wet_after, max_gap_min=70):
    """Total of the contiguous wet run that follows the dry window, its start row,
    sample count and last wet row, measured from the last wet sample onward."""
    if wet_after is None:
        return None, None, 0, None
    vals, times = st.values["rain_mm"], st.times
    total = 0.0
    n = 0
    last_wet = None
    last_wet_i = None
    for i in range(wet_after, len(vals)):
        if vals[i] is None:
            continue
        if vals[i] > 0:
            if last_wet is not None and (times[i] - last_wet).total_seconds() / 60 > max_gap_min:
                break
            total += vals[i]
            n += 1
            last_wet = times[i]
            last_wet_i = i
    return total, wet_after, n, last_wet_i


# ------------------------------------------------------------------ assembly
def _assemble(events, payload, ends=None):
    out: list[Flag] = []
    # a scale_error persists to its next event or the station's record end
    by_sc: dict = {}
    for e in events:
        by_sc.setdefault((e[0], e[1]), []).append(e[2])
    for st_id, ch, t0, size in sorted(events, key=lambda e: (e[0], e[1], e[2])):
        kind, detail = payload[(st_id, ch, t0)][0], payload[(st_id, ch, t0)][1:]
        if kind == "scale_error":
            pre_s, post_s, pre_r, post_r, spread, n_bins, first_post, _sz = detail[0]
            factor_s = pre_s / post_s if post_s else 1.0
            factor_r = pre_r / post_r if post_r else 1.0
            t_end = _window_end(by_sc, st_id, ch, t0, ends.get(st_id) if ends else None)
            flag = Flag(
                station_id=st_id, channel=ch, start=t0, end=t_end,
                issue="scale_error", action="correct",
                note=(f"wind ratio to neighbours {pre_s:.2f} -> {post_s:.2f} from sums "
                      f"(median of per-row ratios {pre_r:.2f} -> {post_r:.2f}); "
                      f"factor x{factor_s:.2f} from sums vs x{factor_r:.2f} from medians "
                      f"(spread {abs(factor_s - factor_r):.2f}); flat across {n_bins} "
                      f"speed bin(s) (spread {spread:.2f}); x{factor_s:.2f} applied from "
                      f"{_fmt(t0)} onward, break uncertain to {_fmt(first_post)}"),
            )
            out.append(flag)
        else:
            note, t_end = detail
            out.append(Flag(station_id=st_id, channel=ch, start=t0, end=t_end,
                            issue="dry_window", action="exclude", note=note))
    return out


def _window_end(by_sc, st_id, ch, t0, record_end):
    later = [t for t in by_sc.get((st_id, ch), []) if t > t0]
    return min(later) if later else record_end


# --------------------------------------------------------------- solar bias
def _ols(xs, ys):
    """Least-squares slope, or None when x has no spread."""
    n = len(xs)
    if n < 2:
        return None
    mx, my = mean(xs), mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _solar_windows(st, stations, rule, known):
    """(window starts, slopes, all residuals, daytime residuals, GHI).

    The response is the station's temperature minus the median of the OTHER
    stations at the same instant. A station's fixed offset is absorbed by the
    regression intercept, so this measures the slope against sunlight, not a
    level, and no lapse-rate correction is needed. Residuals are kept for night
    too, because the day-versus-night bias is part of the evidence.
    """
    ch = "temp_c"
    vals = st.values.get(ch)
    ghi = st.values.get("ghi_wm2")
    if not vals or not ghi:
        return [], [], [], []
    ref = network_median(stations, st.station_id, ch, st.times, known=known,
                         min_peers=rule["solar_min_peers"])
    residual = []
    for i, (v, g, r) in enumerate(zip(vals, ghi, ref)):
        own_bad = flagged(st, i, ch, known, actions=("exclude", "correct"))
        residual.append(v - r if (v is not None and g is not None and r is not None
                                  and not own_bad) else None)
    day_residual = [x if (x is not None and ghi[i] >= rule["solar_day_ghi"]) else None
                    for i, x in enumerate(residual)]
    span_days = rule["solar_window_days"]
    start = st.times[0]
    record_days = (st.times[-1] - start).total_seconds() / 86400.0
    windows = []
    for k in range(max(0, int(record_days - span_days) + 1)):
        lo = start + timedelta(days=k)
        hi = lo + timedelta(days=span_days)
        xs = [ghi[i] for i, t in enumerate(st.times)
              if lo <= t < hi and day_residual[i] is not None]
        ys = [day_residual[i] for i, t in enumerate(st.times)
              if lo <= t < hi and day_residual[i] is not None]
        if len(xs) >= rule["solar_min_samples"]:
            slope = _ols(xs, ys)
            if slope is not None:
                windows.append((lo, slope))
    return windows, residual, day_residual, ghi


def _period_slope(st, day_residual, ghi, lo, hi, min_samples):
    xs, ys = [], []
    for i, t in enumerate(st.times):
        if lo <= t < hi and day_residual[i] is not None:
            xs.append(ghi[i])
            ys.append(day_residual[i])
    return _ols(xs, ys) if len(xs) >= min_samples else None


def _solar_bias(st, stations, rule, known) -> list[Flag]:
    """One flag when the station's OWN temperature-vs-sunlight slope changes
    and the new slope persists, even if its mean offset never moves."""
    windows, residual, day_residual, ghi = _solar_windows(st, stations, rule, known)
    baseline_n = rule["solar_baseline_windows"]
    persist = rule["solar_persist_windows"]
    if len(windows) < baseline_n + persist + 1:
        return []
    base = median(s for _lo, s in windows[:baseline_n])
    threshold = rule["temp_ghi_slope_min"]
    first = None
    sign = 0
    for i in range(baseline_n, len(windows) - persist + 1):
        delta = windows[i][1] - base
        if delta == 0:
            continue
        sign = 1 if delta > 0 else -1
        if all(sign * (windows[j][1] - base) >= threshold
               for j in range(i, i + persist)):
            first = i
            break
    if first is None:
        return []
    # The first sustained window confirms the change; walk back over the ramp
    # where the slope is already more than half the threshold. The onset is a
    # range because a rolling window cannot say which day inside it moved.
    back = first
    while back > baseline_n and sign * (windows[back - 1][1] - base) >= threshold / 2:
        back -= 1
    onset_lo = windows[back][0]
    onset_hi = windows[first][0]
    before = _period_slope(st, day_residual, ghi, st.times[0], onset_lo,
                           rule["solar_min_samples"])
    after = _period_slope(st, day_residual, ghi, onset_hi,
                          st.times[-1] + timedelta(minutes=1), rule["solar_min_samples"])
    if before is None or after is None:
        return []
    if abs(after) < rule["solar_min_new_slope"]:
        return []                            # drifted back through zero: not a new bias
    if sign * (after - before) < threshold:
        return []
    day, night = [], []
    for i, t in enumerate(st.times):
        if t < onset_hi or residual[i] is None:
            continue
        if ghi[i] >= rule["solar_day_ghi"]:
            day.append(residual[i])
        elif ghi[i] <= rule["solar_night_ghi"]:
            night.append(residual[i])
    min_rows = rule["solar_bias_min_rows"]
    if len(day) >= min_rows and len(night) >= min_rows:
        day_m, night_m = median(day), median(night)
        bias = (f"daytime-versus-night bias: daytime median residual {day_m:+.2f} degC "
                f"vs night {night_m:+.2f} (day-night {day_m - night_m:+.2f})")
    else:
        bias = "day-versus-night bias not measurable (too few rows)"
    start_i = next((i for i, t in enumerate(st.times) if t >= onset_lo), 0)
    t0, t1 = st.orig(start_i), st.orig(len(st.times) - 1)
    action = rule["solar_bias_action"]
    note = (f"temperature-vs-sunlight slope before {before:+.4f} -> after {after:+.4f} "
            f"degC per W/m2; new slope holds {persist} rolling "
            f"{rule['solar_window_days']}-day windows; "
            f"onset between {onset_lo:%d %b} and {onset_hi:%d %b}; {bias}")
    if action == "correct":
        note += ("; correct by removing the fitted daytime term, but this is circular "
                 "because GHI defines the correction")
    return [Flag(station_id=st.station_id, channel="temp_c", start=t0, end=t1,
                 issue="solar_bias", action=action, note=note)]


# --------------------------------------------------------------- common mode
def _common_daily(st, ch, rule, known):
    per_day: dict = {}
    for i, (t, v) in enumerate(zip(st.times, st.values.get(ch, []))):
        if v is None or flagged(st, i, ch, known):
            continue
        per_day.setdefault(t.date(), []).append(v)
    return {d: median(vs) for d, vs in per_day.items()
            if len(vs) >= rule["common_mode_min_per_day"]}


def _common_baseline(st, ch, rule, known, day):
    """Median of the station's daily medians on the days before `day`."""
    per_day: dict = {}
    for i, (t, v) in enumerate(zip(st.times, st.values.get(ch, []))):
        if v is None or flagged(st, i, ch, known) or t.date() >= day:
            continue
        per_day.setdefault(t.date(), []).append(v)
    daily = {d: median(vs) for d, vs in per_day.items()
             if len(vs) >= rule["common_mode_min_per_day"]}
    prior = sorted(d for d in daily if d < day)[-rule["common_mode_baseline_days"]:]
    return median(daily[d] for d in prior) if len(prior) >= 2 else None


def _common_clusters(stations, ch, rule, known):
    """Candidate same-sign network events, with each follower's best day."""
    per = {st.station_id: _common_daily(st, ch, rule, known) for st in stations}
    per = {sid: vals for sid, vals in per.items()
           if len(vals) >= rule["common_mode_baseline_days"] + 2}
    if len(per) < rule["common_mode_min_stations"]:
        return []
    base_n = rule["common_mode_baseline_days"]
    mult = rule["common_mode_mad_multiple"]
    stats = {}
    for sid, vals in per.items():
        ds = sorted(vals)
        seq = [vals[d] for d in ds]
        sigma = max(1.4826 * mad([b - a for a, b in zip(seq, seq[1:])]), 1e-9)
        for idx, day in enumerate(ds):
            prev = ds[max(0, idx - base_n):idx]
            if len(prev) < 2:
                continue
            b = median([vals[d] for d in prev])
            stats[(sid, day)] = ((vals[day] - b) / sigma, b, vals[day])
    days = sorted({d for vals in per.values() for d in vals})
    firing = []
    for day in days:
        avail = [sid for sid, vals in per.items() if day in vals and (sid, day) in stats]
        if len(avail) < rule["common_mode_min_stations"]:
            continue
        need = max(rule["common_mode_min_stations"],
                   math.ceil(rule["common_mode_fraction"] * len(avail)))
        neg = [sid for sid in avail if stats[(sid, day)][0] <= -mult]
        pos = [sid for sid in avail if stats[(sid, day)][0] >= mult]
        for sign, group in ((-1, neg), (1, pos)):
            if len(group) >= need:
                firing.append((day, sign))
    clusters = []
    for day, sign in firing:
        if (clusters and clusters[-1]["sign"] == sign
                and (day - clusters[-1]["end"]).days <= 1):
            clusters[-1]["end"] = day
            clusters[-1]["days"].append(day)
        else:
            clusters.append({"start": day, "end": day, "days": [day], "sign": sign})
    out = []
    min_exc = rule["common_mode_min_excursion"].get(ch, 0.0)
    for c in clusters:
        followers = {}
        for sid, vals in per.items():
            best = None
            for day in c["days"]:
                if day not in vals or (sid, day) not in stats:
                    continue
                z, b, med = stats[(sid, day)]
                if (z > 0) != (c["sign"] > 0) or abs(z) < mult:
                    continue
                exc = abs(med - b)
                if exc < min_exc:
                    continue
                if best is None or exc > best[0]:
                    best = (exc, day, z)
            if best is not None:
                followers[sid] = best
        available = {sid for sid, vals in per.items()
                     if any(d in vals and (sid, d) in stats for d in c["days"])}
        need = max(rule["common_mode_min_stations"],
                   math.ceil(rule["common_mode_fraction"] * len(available)))
        if len(followers) < need:
            continue
        score = median(abs(v[2]) for v in followers.values())
        if score < rule["common_mode_event_mad"]:
            continue
        c = dict(c)
        c["followers"] = followers
        c["score"] = score
        c["strength"] = median(v[0] for v in followers.values())
        out.append(c)
    return out


def _common_mode_keeps(stations, rule, known, current=()) -> list[Flag]:
    """One keep row per station and channel that followed the selected event.

    A healthy station gets a keep too: the weather note is evidence that its
    readings are real, not a false positive. A station that does not follow
    (flatlined, masked, or outside the excursion) gets no keep, so its own fault
    flag survives. Downward excursions are preferred because they are the ones
    that mimic a stuck-low sensor; if there is no downward event the strongest
    upward one is used.
    """
    out: list[Flag] = []
    by_id = {st.station_id: st for st in stations}
    for ch in rule["common_mode_channels"]:
        candidates = _common_clusters(stations, ch, rule, known)
        if not candidates:
            continue
        down = [c for c in candidates if c["sign"] < 0]
        up = [c for c in candidates if c["sign"] > 0]
        if rule["common_mode_prefer_downward"] and down:
            chosen = max(down, key=lambda c: (c["score"], c["strength"]))
        elif up:
            chosen = max(up, key=lambda c: (c["score"], c["strength"]))
        elif down:
            chosen = max(down, key=lambda c: (c["score"], c["strength"]))
        else:
            continue
        sign = chosen["sign"]
        min_exc = rule["common_mode_min_excursion"].get(ch, 0.0)
        unit = "degC" if ch == "temp_c" else "hPa"
        if ch == "temp_c":
            label = "cold snap" if sign < 0 else "warm spell"
        else:
            label = "pressure low" if sign < 0 else "pressure high"
        for sid, (_exc, _day, _z) in chosen["followers"].items():
            st = by_id[sid]
            best = None
            for i, (t, v) in enumerate(zip(st.times, st.values.get(ch, []))):
                if (t.date() not in chosen["days"] or v is None
                        or flagged(st, i, ch, known)):
                    continue
                b = _common_baseline(st, ch, rule, known, t.date())
                if b is None:
                    continue
                delta = v - b
                if (delta > 0) != (sign > 0) or abs(delta) < min_exc:
                    continue
                if best is None or (delta < best[0] if sign < 0 else delta > best[0]):
                    best = (delta, t, i)
            if best is None:
                continue
            delta, _t, i = best
            t = st.orig(i)
            note = (f"network-wide {label} {chosen['start']:%d %b}-{chosen['end']:%d %b}: "
                    f"{len(chosen['followers'])} stations moved together; this station's "
                    f"largest excursion {delta:+.1f} {unit} at {_fmt(t)}; real weather, "
                    f"not a sensor fault")
            out.append(Flag(station_id=sid, channel=ch, start=t, end=t,
                            issue="common_mode", action="keep", note=note))
    return out
