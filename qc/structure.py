"""Structure checks (tier 1), channel 'all'.

- duplicate timestamp        -> correct, drop the copy
- gap longer than the limit  -> keep (a gap is real; say how many samples are missing)
- timestamp decreases        -> correct, sort
Flag the MISSING samples for a gap (first to last missing), not the neighbouring good rows.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from statistics import median

from . import clock
from .evidence import Flag
from .load import Station, sampling_interval
from .rules import RULES


def run(stations: list[Station], known=()) -> list[Flag]:
    """Return flags for every station.

    A station with a known clock offset gets no duplicate/out_of_order rows:
    both are consequences of the shift and are folded into the clock row. Its
    remaining windows are converted to corrected UTC.
    """
    limit = timedelta(minutes=RULES["structure"]["gap_min_minutes"])
    stations = [st for st in stations if st.times]
    clocked = {f.station_id for f in known if f.issue == "clock_offset"}
    flags: list[Flag] = []
    for st in stations:
        cadence = timedelta(minutes=sampling_interval(st))
        if st.station_id in clocked:
            flags += _gaps(st, cadence, limit)
            flags += _metadata(st, RULES["structure"])
            continue
        dups = _duplicates(st, cadence)
        flags += dups
        flags += _gaps(st, cadence, limit)
        flags += _decreasing(st, dups)
        flags += _metadata(st, RULES["structure"])
    if clocked:
        for f in flags:
            if f.station_id in clocked:
                _to_utc(stations, f)
    return flags


def _to_utc(stations: list[Station], flag: Flag) -> None:
    """Shift a logger-time window to corrected UTC for a clock-offset station."""
    st = next(s for s in stations if s.station_id == flag.station_id)
    for lo, hi, off_s in clock.shifts(st):
        if st.times[lo] <= flag.start <= st.times[hi]:
            flag.start += timedelta(seconds=off_s)
        if st.times[lo] <= flag.end <= st.times[hi]:
            flag.end += timedelta(seconds=off_s)


def _fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


def _duplicates(st: Station, cadence: timedelta) -> list[Flag]:
    """One flag per contiguous run of repeated timestamps."""
    counts = Counter(st.times)
    dup_ts = sorted(t for t in counts if counts[t] > 1)
    if not dup_ts:
        return []
    flags: list[Flag] = []
    run_start = dup_ts[0]
    prev = dup_ts[0]
    n_events = 1
    total_copies = counts[dup_ts[0]] - 1

    def close(end: datetime, events: int, copies: int) -> Flag:
        extra = "copy" if copies == 1 else "copies"
        return Flag(
            station_id=st.station_id, channel="all", start=run_start, end=end,
            issue="duplicate", action="correct",
            note=(f"{copies} extra {extra} on {events} timestamp(s) "
                  f"({_fmt(run_start)} to {_fmt(end)}); later copies dropped, first kept"),
        )

    for t in dup_ts[1:]:
        if t - prev <= cadence:                   # same run, extend it
            total_copies += counts[t] - 1
            n_events += 1
        else:
            flags.append(close(prev, n_events, total_copies))
            run_start, n_events, total_copies = t, 1, counts[t] - 1
        prev = t
    flags.append(close(prev, n_events, total_copies))
    return flags


def _gaps(st: Station, cadence: timedelta, limit: timedelta) -> list[Flag]:
    """Flag the missing samples between two good rows, first missing to last missing."""
    flags: list[Flag] = []
    for a, b in zip(st.times, st.times[1:]):
        step = b - a
        if step <= limit:
            continue
        # Missing samples: a+cadence .. b-cadence. If the gap is not a whole
        # number of intervals, round the count to the nearest one.
        n_missing = max(1, round(step / cadence) - 1)
        first, last = a + cadence, b - cadence
        if last < first:                      # gap barely over the limit
            first = last = a + cadence
        mins = step.total_seconds() / 60
        flags.append(Flag(
            station_id=st.station_id, channel="all", start=first, end=last,
            issue="gap", action="keep",
            note=(f"no data for {mins:.0f} min ({_fmt(a)} to {_fmt(b)}); "
                  f"~{n_missing} sample(s) missing"),
        ))
    return flags


def _metadata(st: Station, rule: dict) -> list[Flag]:
    """Install coordinates far from the GPS median: keep, because the source is unresolved."""
    if st.lat is None or st.lon is None:
        return []
    fixes = [f for f in st.gps
             if f.valid and f.checksum_ok and f.lat is not None and f.lon is not None]
    if len(fixes) < 10:
        return []
    glat = median(f.lat for f in fixes)
    glon = median(f.lon for f in fixes)
    offset = max(abs(st.lat - glat), abs(st.lon - glon))
    if offset <= rule["metadata_max_offset_deg"]:
        return []
    lo, hi = min(st.orig(0), st.orig(len(st.times) - 1)), max(st.orig(0), st.orig(len(st.times) - 1))
    return [Flag(
        station_id=st.station_id, channel="metadata", start=lo, end=hi,
        issue="metadata_mismatch", action="keep",
        note=(f"install {st.lat:.4f},{st.lon:.4f} vs GPS median {glat:.4f},{glon:.4f} "
              f"over {len(fixes)} valid fixes: {offset:.3f} deg apart; coordinate source "
              f"unresolved, needs a site survey or a second receiver"),
    )]


def _decreasing(st: Station, duplicates=()) -> list[Flag]:
    """Timestamp goes backwards: flag the affected region, corrected by sorting.

    An inversion that overlaps a duplicate block is the join the duplicate made,
    so it is folded into that duplicate row instead of becoming a second flag.
    """
    bad = [i for i in range(1, len(st.times)) if st.times[i] < st.times[i - 1]]
    if not bad:
        return []
    # The disorder touches rows i-1 and i of each inversion. Merge adjacent
    # inversions into one contiguous window; write one flag per region.
    regions: list[tuple[Flag, int]] = []
    region_hi = bad[0]
    lo_t, hi_t = st.times[bad[0]], st.times[bad[0]]
    n_inv = 1

    def close(n: int) -> tuple[Flag, int]:
        noun = "inversion" if n == 1 else "inversions"
        return Flag(
            station_id=st.station_id, channel="all", start=lo_t, end=hi_t,
            issue="out_of_order", action="correct",
            note=(f"{n} timestamp {noun} across {_fmt(lo_t)} to {_fmt(hi_t)}; "
                  "sorted by timestamp"),
        ), n

    for i in bad[1:]:
        if i - region_hi <= 2:                # adjacent inversions, one region
            region_hi = i
            n_inv += 1
            lo_t = min(lo_t, st.times[i], st.times[i - 1])
            hi_t = max(hi_t, st.times[i], st.times[i - 1])
        else:
            regions.append(close(n_inv))
            region_hi = i
            n_inv = 1
            lo_t = hi_t = st.times[i]
    regions.append(close(n_inv))
    kept: list[Flag] = []
    for f, n in regions:
        cover = next((d for d in duplicates if _is_duplicate_join(f, d, st)), None)
        if cover is not None:
            noun = "inversion" if n == 1 else "inversions"
            cover.note += f"; {n} timestamp {noun} at the join folded in"
        else:
            kept.append(f)
    return kept


def _is_duplicate_join(f: Flag, d: Flag, st: Station) -> bool:
    """True when an inversion is only the boundary of a duplicated block.

    A block appended out of time order creates one inversion at its first row;
    a block inserted mid-record also creates one at the row after its last.
    A genuine shuffle inside or across the block spans more than one timestamp
    and is not folded.
    """
    if f.start != f.end:
        return False
    if f.start == d.start:
        return True
    after = [t for t in st.times if t > d.end]
    return bool(after) and f.start == min(after)
