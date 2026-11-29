"""Clock check (tier 2).

GPS time minus logger time: a constant offset of nearly a whole number of hours
over many samples -> correct by the offset, then dedupe. Estimate the offset
from the fixes; never hardcode it. The raw delta is normalised mod 24 h first:
a logger on local time alternates between +6 h and -18 h depending on which
replication of the hour it thinks it is on, and both mean the same correction.

Evidence is only the RMC fixes (they carry the date). If a pack has no usable
NMEA, this stage flags nothing; the daylight-curve cross-check lives in the
report, not in the detection path.

Segments are contiguous in GPS time (the true clock), not in logger time: after
a revert the stamp strings of the wrong-clock period overlap those of the good
period on the same day, so ordering by stamp would scramble the boundary.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from statistics import mean

from .evidence import Flag
from .load import Station
from .rules import RULES

DAY_SECONDS = 86400


def run(stations: list[Station]) -> list[Flag]:
    """Return clock_offset flags for every station."""
    stations = [st for st in stations if st.times]
    return [f for st in stations for f in _clock_offset(st)]


def _fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


def _whole_hour(delta_s: float, tol_s: int) -> float | None:
    """Delta normalised to (-12 h, +12 h] and rounded to a whole hour, else None."""
    r = delta_s % DAY_SECONDS
    if r > DAY_SECONDS / 2:
        r -= DAY_SECONDS
    nearest = round(r / 3600) * 3600
    if abs(r - nearest) <= tol_s:
        return nearest
    return None


def segments(st: Station) -> list[dict]:
    """Contiguous whole-hour clock regimes for a station, in GPS time.

    {off, n, gps_lo, gps_hi} per regime; healthy stations only produce off == 0.
    """
    rule = RULES["clock"]
    pairs = [(f.logger_time, f.gps_time) for f in st.gps
             if f.checksum_ok and f.valid and f.gps_time is not None]
    if not pairs:
        return []                            # no usable NMEA: no clock evidence
    segments: list[dict] = []
    for logger, gps in pairs:
        off = _whole_hour((gps - logger).total_seconds(), rule["whole_hour_tolerance_s"])
        if off is None:
            continue                         # not near any whole hour
        seg = segments[-1] if segments else None
        if seg and off == seg["off"] and (gps - seg["gps_hi"]).total_seconds() <= 6 * 3600:
            seg["gps_hi"] = gps
            seg["n"] += 1
        else:
            segments.append({"off": off, "gps_lo": gps, "gps_hi": gps, "n": 1})
    # Keep short regimes: a brief healthy tail after a revert still marks the
    # end of the wrong-clock window. The flagging and correction paths below
    # apply min_samples only to the regime they act on.
    return segments


def shifts(st: Station) -> list[tuple[int, int, float]]:
    """(first affected row, last affected row, offset seconds) per wrong-clock regime.

    The shared detection used both by the flags and by the corrected working copy.
    A revert ends the window: healthy rows after it are never shifted.
    """
    rule = RULES["clock"]
    segs = segments(st)
    out = []
    for k, seg in enumerate(segs):
        off = seg["off"]
        if off == 0 or seg["n"] < rule["min_samples"]:
            continue                         # healthy, or too little evidence
        lo_idx, hi_idx, _ = _window(st, segs, k)
        out.append((lo_idx, hi_idx, off))
    return out


def _clock_offset(st: Station) -> list[Flag]:
    rule = RULES["clock"]
    segs = segments(st)
    flags: list[Flag] = []
    for k, seg in enumerate(segs):
        off = seg["off"]
        if off == 0 or seg["n"] < rule["min_samples"]:
            continue                         # healthy, or too few fixes to trust
        flags.append(_flag(st, segs, k, rule))
    return flags


def _flag(st: Station, segs: list[dict], k: int, rule) -> Flag:
    seg = segs[k]
    off_s = seg["off"]
    lo_idx, hi_idx, _ = _window(st, segs, k)
    start = st.times[lo_idx] + timedelta(seconds=off_s)
    end = st.times[hi_idx] + timedelta(seconds=off_s)

    stamps = Counter(st.times)
    dup_ts = sum(1 for c in stamps.values() if c > 1)
    extra = sum(c - 1 for c in stamps.values() if c > 1)
    inversions = sum(1 for i in range(1, len(st.times)) if st.times[i] < st.times[i - 1])
    folded = []
    if dup_ts:
        folded.append(f"{dup_ts} duplicate timestamp(s) ({extra} extra copies)")
    if inversions:
        folded.append(f"{inversions} inversion(s)")
    tail = (f"; {' and '.join(folded)} folded into this row" if folded
            else "; no duplicate or out-of-order rows")
    hours = off_s / 3600
    note = (f"GPS time minus logger time is {hours:+.0f} h over {seg['n']} fix(es); "
            f"{hours:+.0f} h applied to rows stamped after {_fmt(st.times[lo_idx])} "
            f"logger time{tail}")
    return Flag(station_id=st.station_id, channel="all", start=start, end=end,
                issue="clock_offset", action="correct", note=note)


def _window(st: Station, segs: list[dict], k: int) -> tuple[int, int, float]:
    """First and last affected row of the wrong-clock regime `segs[k]`."""
    seg = segs[k]
    off = seg["off"]
    lo = _start_row(st, seg["gps_lo"] - timedelta(seconds=off), off)
    if k + 1 < len(segs):
        hi = _end_row(st, seg, segs[k + 1], off)
    else:
        hi = len(st.times) - 1
    return lo, max(lo, hi), off


def _cadence(st: Station) -> timedelta:
    return timedelta(minutes=mean(
        (b - a).total_seconds() / 60
        for a, b in zip(st.times, st.times[1:]) if b > a
    ) if len(st.times) > 1 else 10)


def _start_row(st: Station, logger_lo: datetime, off_s: float) -> int:
    """First affected row.

    Refine the edge: within a day of it, a revert shows as a stamp jump of
    (cadence - offset). Rows from that row onward carry the wrong clock. A
    clock corrected forward (stamps jump ahead) is found the same way.
    """
    cadence = _cadence(st)
    for i in range(1, len(st.times)):
        if not (logger_lo - timedelta(days=1) <= st.times[i] <= logger_lo + timedelta(days=1)):
            continue
        jump = (st.times[i] - st.times[i - 1]).total_seconds()
        if abs(jump - (cadence.total_seconds() - off_s)) <= 3 * cadence.total_seconds():
            return i
    return _row_at(st, logger_lo - cadence)


def _end_row(st: Station, seg: dict, nxt: dict, off_s: float) -> int:
    """Last affected row before the clock reverts.

    The revert shows as a stamp jump of (cadence + offset). If the jump is not
    visible, stop just before the next regime's first GPS fix.
    """
    logger_hi = seg["gps_hi"] - timedelta(seconds=off_s)
    cadence = _cadence(st)
    for i in range(len(st.times) - 1, 0, -1):
        if not (logger_hi - timedelta(days=1) <= st.times[i - 1] <= logger_hi + timedelta(days=1)):
            continue
        jump = (st.times[i] - st.times[i - 1]).total_seconds()
        if abs(jump - (cadence.total_seconds() + off_s)) <= 3 * cadence.total_seconds():
            return i - 1
    bound = nxt["gps_lo"] - timedelta(seconds=off_s)
    for i in range(len(st.times) - 1, -1, -1):
        if st.times[i] < bound:
            return i
    return 0


def _row_at(st: Station, t: datetime) -> int:
    """Index of the first row at or after t."""
    for i, ts in enumerate(st.times):
        if ts >= t:
            return i
    return len(st.times) - 1
