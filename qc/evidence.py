"""Flag objects, window merging and the flags.csv writer."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional

COLUMNS = ["station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"]
ACTIONS = ("exclude", "correct", "keep")
SPECIAL_CHANNELS = ("all", "metadata")
TS_OUT = "%Y-%m-%d %H:%M"


@dataclass
class Flag:
    station_id: str
    channel: str            # a data column name, "all" or "metadata"
    start: datetime         # first affected sample, UTC
    end: datetime           # last affected sample, UTC (equal to start for a single sample)
    issue: str              # a few lowercase words
    action: str             # exclude | correct | keep
    note: str               # one sentence of evidence; for correct, say how


def validate(flag: Flag, valid_channels: Optional[Iterable[str]] = None) -> None:
    if flag.action not in ACTIONS:
        raise ValueError(f"{flag.station_id}: action must be one of {ACTIONS}, got {flag.action!r}")
    if flag.end < flag.start:
        raise ValueError(f"{flag.station_id}: end before start ({flag.start} > {flag.end})")
    if flag.start.tzinfo is None or flag.end.tzinfo is None:
        raise ValueError(f"{flag.station_id}: naive datetime in flag")
    if valid_channels is not None and flag.channel not in set(valid_channels) | set(SPECIAL_CHANNELS):
        raise ValueError(f"{flag.station_id}: unknown channel {flag.channel!r}")
    if not flag.issue.strip() or not flag.note.strip():
        raise ValueError(f"{flag.station_id}: issue and note must not be empty")


# How specific a fault family is: when two flags cover the same station and
# channel in overlapping windows, the more specific diagnosis wins -- a measured
# calibration fault (scale_error) over a generic step, a clock correction over
# anything else on 'all', a step rather than a plain gap under it.
SPECIFICITY = {
    "gap": 0, "step": 1, "flatline": 2, "out_of_range": 2, "dry_window": 3,
    "sentinel": 4, "clock_offset": 4, "duplicate": 5, "out_of_order": 5,
    "common_mode": 5, "scale_error": 6, "solar_bias": 7,
}


def merge(flags: list[Flag], step: timedelta = timedelta(minutes=10)) -> list[Flag]:
    """One row per contiguous window per station/channel/issue/action, then drop
    any flag whose window overlaps a more specific diagnosis of the same
    station and channel."""
    out: list[Flag] = []
    for f in sorted(flags, key=lambda x: (x.station_id, x.channel, x.issue, x.action, x.start)):
        prev = out[-1] if out else None
        if (prev and (prev.station_id, prev.channel, prev.issue, prev.action)
                == (f.station_id, f.channel, f.issue, f.action) and f.start <= prev.end + step):
            prev.end = max(prev.end, f.end)
        else:
            out.append(Flag(**vars(f)))
    specific = sorted(out, key=lambda f: -SPECIFICITY.get(f.issue, -1))
    kept: list[Flag] = []
    dropped: set[int] = set()
    for i, f in enumerate(specific):
        rank = SPECIFICITY.get(f.issue, -1)
        if i in dropped:
            continue
        kept.append(f)
        if f.issue == "common_mode" and f.action == "keep":
            continue                         # contextual weather note, not a competing
                                             # diagnosis: it neither hides nor is hidden
        for k in range(i + 1, len(specific)):
            g = specific[k]
            if g.issue == "common_mode" and g.action == "keep":
                continue                     # keep the weather note beside a real fault
            if SPECIFICITY.get(g.issue, -1) < rank and \
                    (f.station_id, f.channel) == (g.station_id, g.channel) and \
                    g.start <= f.end and f.start <= g.end:
                dropped.add(k)
    return kept


def write_flags(flags: list[Flag], path: Path, valid_channels: Optional[Iterable[str]] = None) -> int:
    """Write flags.csv (header always present). Returns the number of rows written."""
    for f in flags:
        validate(f, valid_channels)
    rows = sorted(flags, key=lambda f: (f.station_id, f.start, f.channel))
    with Path(path).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for f in rows:
            w.writerow([
                f.station_id, f.channel,
                f.start.strftime(TS_OUT), f.end.strftime(TS_OUT),
                f.issue.strip().lower(), f.action,
                " ".join(f.note.split()),
            ])
    return len(rows)
