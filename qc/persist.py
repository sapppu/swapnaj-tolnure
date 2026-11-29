"""Persistence checks (flatline and step, tier 1; isolated sentinels, tier 3).

Flatline: a long run of identical samples. Zero runs in ghi_wm2 / rain_mm are
normal, a resting wind vane reads a constant direction, and a run that shows up
at half the network at once is weather (the 03-01 overcast morning) -- none of
those is a fault. Windows an earlier stage already excluded are the same fault,
not a second one.

Step: the station's level jumps AND the network does not move with it. The
check therefore runs on the station-minus-network residual, not the raw
series: the day/night cycle and passing fronts shift every station together,
while a sensor swap moves one station alone. Detection runs on narrow blocks
(fast, localises the jump to one sample); a candidate is kept only if the
residual difference measured on wide blocks (step_persist_hours apart) also
clears the noise threshold. The step size in the note is measured from the
data, never assumed.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import math
import statistics as st_mod
from statistics import median
from typing import Optional, Sequence

from .change import boundaries, daily_medians, drop_reference_leak, flagged, \
    localise, mad, network_mean
from .evidence import Flag
from .load import Station, sampling_interval
from .rules import RULES


def run(stations: list[Station], known: Sequence[Flag] = ()) -> list[Flag]:
    """Flags for flatline and step checks. `known` holds flags from earlier stages
    so a window they already excluded is not reported a second time."""
    stations = [st for st in stations if st.times]
    rule = RULES["persistence"]
    flatline_runs: list[tuple] = []  # sid, channel, start, end, value, run length
    for st in stations:
        flatline_runs += _flatline_runs(st, rule)
    kept = _drop_common_mode(flatline_runs, len(stations), rule)
    kept = _drop_resolution_cap(kept, stations, rule)
    flags = [_flatline_flag(*r) for r in kept if not _already_excluded(r, known)]
    for st in stations:
        flags += _sentinel_flags(st, rule, known)
    events = []                             # (station, channel, change time, measured size)
    for st in stations:
        events += _step_events_for(st, stations, rule, known)
    events = drop_reference_leak(events)
    flags += _assemble_steps(events, stations)
    return flags


def _fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ flatline
def _flatline_runs(st, rule):
    """(sid, channel, first, last, value) for every long identical run."""
    min_run = rule["flatline_min_run"]
    exempt_zero = set(rule["flatline_exempt_zero"])
    exempt_ch = set(rule["flatline_exempt_channels"])
    runs = []
    for ch in st.channels:
        if ch in exempt_ch:
            continue
        vals = st.values[ch]
        i = 0
        while i < len(vals):
            v = vals[i]
            j = i
            while j + 1 < len(vals) and vals[j + 1] is not None and vals[j + 1] == v:
                j += 1
            if v is not None and j - i + 1 >= min_run and not (v == 0 and ch in exempt_zero):
                lo, hi = min(st.orig(i), st.orig(j)), max(st.orig(i), st.orig(j))
                runs.append((st.station_id, ch, lo, hi, v, j - i + 1))
            i = j + 1
    return runs


def _flatline_flag(sid, ch, start, end, v, n) -> Flag:
    return Flag(
        station_id=sid, channel=ch, start=start, end=end,
        issue="flatline", action="exclude",
        note=(f"identical {v:g} for {n} consecutive sample(s) "
              f"({_fmt(start)} to {_fmt(end)})"),
    )


def _drop_common_mode(runs, n_stations, rule):
    """A run that overlaps a run of the same channel at >= fraction of the other
    stations happens to the network, not to one sensor."""
    frac = rule["common_mode_fraction"]
    out = []
    for r in runs:
        _, ch, s, e, _, _n = r
        others = sum(1 for o in runs if o[1] == ch and o[2] < e and o[3] > s) - 1
        denom = max(1, n_stations - 1)
        if others / denom < frac:
            out.append(r)
    return out


def _drop_resolution_cap(runs, stations, rule):
    """A short nonzero rain run at the gauge's smallest tip is resolution capping,
    not a stuck gauge, when most peers were wet during the same window.

    The test is general: the value must be the station's own smallest nonzero
    rain sample, the run must be no longer than the cap, and at least half the
    peers must record some rain in the window. A stuck gauge in dry weather, or
    a long run, is still flagged.
    """
    max_run = rule["flatline_resolution_max_run"]
    frac = rule["common_mode_fraction"]
    by_id = {st.station_id: st for st in stations}
    out = []
    for r in runs:
        sid, ch, s, e, v, n = r
        if ch != "rain_mm" or v is None or v <= 0 or n > max_run:
            out.append(r)
            continue
        st = by_id[sid]
        nonzero = [x for x in st.values.get(ch, []) if x is not None and x > 0]
        if not nonzero or v > min(nonzero) + 1e-12:
            out.append(r)
            continue
        idxs = [i for i, t in enumerate(st.times) if s <= st.orig(i) <= e]
        peers = wet = 0
        for other in stations:
            if other.station_id == sid or ch not in other.values:
                continue
            peers += 1
            vals = dict(zip(other.times, other.values[ch]))
            total = sum(vals[t] for t in (st.times[i] for i in idxs)
                        if vals.get(t) is not None)
            if total > 0:
                wet += 1
        if peers and wet / peers >= frac:
            continue                         # light rain at the gauge's resolution
        out.append(r)
    return out


def _already_excluded(run, known) -> bool:
    """True if an earlier stage already excluded this window (same fault, one row)."""
    sid, ch, s, e, _v, _n = run
    return any(k.station_id == sid and k.channel == ch and k.action == "exclude"
               and s <= k.end and e >= k.start for k in known)


# ---------------------------------------------------------------- sentinels
def _percentile(xs, p: float) -> float:
    """Linear-interpolated percentile of a non-empty sequence."""
    ordered = sorted(xs)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def _circular_ref(values) -> float:
    """Circular mean, in degrees, used as the unwrap origin."""
    s = sum(math.sin(math.radians(v)) for v in values)
    c = sum(math.cos(math.radians(v)) for v in values)
    return math.degrees(math.atan2(s, c)) % 360.0


def _unwrap(v: float, ref: float) -> float:
    """Direction nearest to `ref`: 360 and 0 become neighbours, not extremes."""
    return ref + ((v - ref + 180.0) % 360.0 - 180.0)


def _sentinel_flags(st, rule, known) -> list[Flag]:
    """One row for a sample that is isolated from BOTH neighbours and from its
    own station's percentile band. The local median/MAD makes the test scale
    free; a flat run gives MAD=0 and is left to the flatline check, not called a
    sentinel. Directions are unwrapped around their circular mean so a 0/360
    wrap is not mistaken for a jump. Already-excluded or already-corrected rows
    are not re-reported."""
    band = rule["sentinel_percentile_band"]
    mult = rule["sentinel_mad_multiple"]
    half = rule["sentinel_half_window"]
    min_local = rule["sentinel_min_local"]
    circular_ch = set(rule["sentinel_circular_channels"])
    out: list[Flag] = []
    for ch in st.channels:
        vals = st.values.get(ch)
        if not vals:
            continue
        present = [v for v in vals if v is not None]
        if len(present) < rule["sentinel_min_samples"]:
            continue
        circular = ch in circular_ch
        if circular:
            ref = _circular_ref(present)

            def project(v, ref=ref):
                return _unwrap(v, ref)

            base = [project(v) for v in present]
        else:
            def project(v):
                return v

            base = present
        lo, hi = _percentile(base, band[0]), _percentile(base, band[1])
        for i, v in enumerate(vals):
            if v is None:
                continue
            vt = project(v)
            if not (vt < lo or vt > hi):
                continue
            if i == 0 or i + 1 >= len(vals) or vals[i - 1] is None or vals[i + 1] is None:
                continue
            if flagged(st, i, ch, known, actions=("exclude", "correct")):
                continue
            local = [x for j, x in enumerate(vals[max(0, i - half):i + half + 1],
                                              start=max(0, i - half))
                     if j != i and x is not None]
            if len(local) < min_local:
                continue
            if circular:
                # localise the angular reference too: a vane that spends part of
                # the record in another sector must not make its own neighbours
                # look half a turn apart
                local_ref = _circular_ref(local)
                local = [_unwrap(x, local_ref) for x in local]
                local_v = _unwrap(v, local_ref)
                prev_t, next_t = _unwrap(vals[i - 1], local_ref), _unwrap(vals[i + 1], local_ref)
            else:
                local_v = v
                prev_t, next_t = vals[i - 1], vals[i + 1]
            centre = median(local)
            spread = 1.4826 * mad(local)
            if spread <= 0:
                continue
            if (min(abs(local_v - prev_t), abs(local_v - next_t)) <= mult * spread
                    or abs(local_v - centre) <= mult * spread):
                continue
            t = st.orig(i)
            out.append(Flag(
                station_id=st.station_id, channel=ch, start=t, end=t,
                issue="sentinel", action="correct",
                note=(f"isolated {v:g} between {vals[i - 1]:g} and {vals[i + 1]:g} "
                      f"(local MAD {spread:.3g}); outside own "
                      f"{band[0]:g}-{band[1]:g} percentile band "
                      f"{lo:.3g}..{hi:.3g}; set to missing"),
            ))
    return out


# ---------------------------------------------------------------------- step
def _step_events_for(st, stations, rule, known=()):
    """(station, channel, change time, measured size) for persistent level moves."""
    events = []
    for ch in rule["step_channels"]:
        vals = st.values.get(ch)
        if not vals:
            continue
        net = network_mean(stations, st.station_id, ch, st.times, known=known)
        resid = [(a - b if (a is not None and b is not None) else None)
                 for a, b in zip(vals, net)]
        if sum(x is not None for x in resid) < rule["step_min_samples_per_day"] * 5:
            continue                         # not enough network coverage to judge a change
        days, meds = daily_medians(st.times, resid, rule["step_min_samples_per_day"])
        frozen = [(lo, hi) for _sid, c, lo, hi, _v, _n
                  in _flatline_runs(st, rule) if c == ch]
        for j in boundaries(days, meds, rule["step_mad_multiple"], rule["step_verify_days"]):
            ic = localise(st.times, resid, days, j)
            if ic is None:
                continue
            pre = [x for x in resid[:ic - 1] if x is not None]
            post = [x for i, x in enumerate(resid) if x is not None
                    and st.times[i] > days[j + 1].replace(hour=23, minute=50)]
            t_change, size = st.orig(ic), (median(post) - median(pre) if pre and post else 0.0)
            if size == 0:
                continue
            if any(lo <= t_change <= hi for lo, hi in frozen):
                continue                     # a level change into a frozen sensor is
                                             # the flatline fault, not a sensor swap
            events.append((st.station_id, ch, t_change, size))
    return events


def _assemble_steps(events, stations):
    last_ts = {s.station_id: max(s.times) for s in stations}
    out = []
    for st_id, ch, t_change, size in sorted(events, key=lambda e: (e[0], e[1], e[2])):
        later = [e[2] for e in events if e[0] == st_id and e[1] == ch and e[2] > t_change]
        t_end = min(later) if later else last_ts[st_id]
        t_end = max(t_end, t_change)         # never let the window collapse backwards
        sign = "-" if size > 0 else "+"
        unit = "hPa" if ch == "pressure_hpa" else "degC"
        basis = (" (raw station pressure, not sea-level reduced)"
                 if ch == "pressure_hpa" else "")
        out.append(Flag(
            station_id=st_id, channel=ch, start=t_change, end=t_end,
            issue="step", action="correct",
            note=(f"level shifts {size:+.2f} {unit} against the network at "
                  f"{_fmt(t_change)}; {sign}{abs(size):.2f} {unit} applied to later "
                  f"rows{basis}"),
        ))
    return out
