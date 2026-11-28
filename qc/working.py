"""Corrected working copies for the later stages.

After the structure and clock stages, each station gets a working copy with
duplicate timestamps dropped (later copies, matching the structure rule), the
estimated clock offset applied to the affected rows, and the rows sorted. The
persistence and agreement checks run on these.

Flags stay honest about the original record: a working copy keeps
`orig_times`, the stamps exactly as logged, and detectors report their windows
in those original stamps. The clock_offset flag itself stays in corrected time,
as decided for the shifted station in notes/findings.md.
"""
from __future__ import annotations

from datetime import timedelta

from . import clock
from .load import Station


def build(stations: list[Station]) -> list[Station]:
    out: list[Station] = []
    for st in stations:
        out.append(_corrected(st))
    return out


def _corrected(st: Station) -> Station:
    times = list(st.times)
    orig = list(st.times)
    for lo, hi, off_s in clock.shifts(st):
        for i in range(lo, hi + 1):
            times[i] = times[i] + timedelta(seconds=off_s)

    # sort (stable: equal stamps keep file order), then drop later copies
    order = sorted(range(len(times)), key=lambda i: (times[i], i))
    keep: list[int] = []
    seen: set = set()
    for i in order:
        if times[i] in seen:
            continue
        seen.add(times[i])
        keep.append(i)

    values = {c: [st.values[c][i] for i in keep] for c in st.channels}
    return Station(
        station_id=st.station_id, name=st.name, lat=st.lat, lon=st.lon,
        elevation_m=st.elevation_m, interval_min=st.interval_min,
        channels=list(st.channels),
        times=[times[i] for i in keep],
        orig_times=[orig[i] for i in keep],
        values=values,
        gps=list(st.gps),
        skipped_rows=st.skipped_rows,
    )
