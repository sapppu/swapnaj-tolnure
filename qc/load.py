"""Load a pack folder into Station objects. Standard library only.

Conventions
-----------
* Every timestamp is a timezone-aware UTC datetime. No naive datetimes leave this module.
* Channels are discovered from the CSV header, never hardcoded.
* Row order is preserved exactly as in the file, so duplicate and out-of-order
  timestamps stay visible to the structure checks.
* A structurally broken pack raises PackError; individual bad rows are skipped
  and counted so one stray line cannot kill a run on an unseen pack.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

UTC = timezone.utc
TS_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S")


class PackError(Exception):
    """The pack is unusable. Message is a single line for stderr."""


@dataclass
class GpsFix:
    logger_time: datetime
    kind: str                        # "RMC" or "GGA"
    gps_time: Optional[datetime]     # RMC only (carries the date)
    lat: Optional[float]
    lon: Optional[float]
    alt_m: Optional[float]           # GGA only
    valid: bool                      # RMC status A, or GGA fix quality > 0
    checksum_ok: bool


@dataclass
class Station:
    station_id: str
    name: str
    lat: Optional[float]
    lon: Optional[float]
    elevation_m: Optional[float]
    interval_min: Optional[int]
    channels: list[str] = field(default_factory=list)
    times: list[datetime] = field(default_factory=list)
    values: dict[str, list[Optional[float]]] = field(default_factory=dict)
    gps: list[GpsFix] = field(default_factory=list)
    skipped_rows: int = 0
    orig_times: Optional[list[datetime]] = None   # set on corrected working copies

    def orig(self, i: int) -> datetime:
        """Flag timestamp for row i: corrected UTC on a corrected working copy."""
        if self.orig_times is not None:
            return self.orig_times[i]
        return self.times[i]


def parse_ts(text: str) -> Optional[datetime]:
    text = text.strip()
    for fmt in TS_FORMATS:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def parse_float(text: Optional[str]) -> Optional[float]:
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def sampling_interval(st: Station) -> int:
    """Expected sampling interval in minutes: stations.csv first, else the modal
    time diff in the data. Falls back to 10 min when neither is available."""
    if st.interval_min:
        return st.interval_min
    diffs = Counter(
        round((b - a).total_seconds() / 60)
        for a, b in zip(st.times, st.times[1:])
        if b > a
    )
    if diffs:
        most = diffs.most_common(1)[0][0]
        if most > 0:
            return most
    return 10


# --------------------------------------------------------------------------- NMEA
def nmea_checksum_ok(sentence: str) -> bool:
    if not sentence.startswith("$") or "*" not in sentence:
        return False
    body, _, tail = sentence[1:].partition("*")
    calc = 0
    for ch in body:
        calc ^= ord(ch)
    return tail[:2].upper() == f"{calc:02X}"


def _dm_to_deg(value: str, hemi: str) -> Optional[float]:
    try:
        v = float(value)
    except ValueError:
        return None
    deg = int(v // 100)
    out = deg + (v - deg * 100) / 60.0
    return -out if hemi in ("S", "W") else out


def parse_gps_line(line: str) -> Optional[GpsFix]:
    line = line.strip()
    if not line or "," not in line:
        return None
    stamp, _, sentence = line.partition(",")
    logger_time = parse_ts(stamp)
    if logger_time is None or not sentence.startswith("$"):
        return None
    f = sentence.split("*")[0].split(",")
    ok = nmea_checksum_ok(sentence)
    try:
        if f[0].endswith("RMC"):
            valid = f[2] == "A"
            lat = _dm_to_deg(f[3], f[4]) if valid else None
            lon = _dm_to_deg(f[5], f[6]) if valid else None
            gps_time = None
            if valid and len(f) > 9 and len(f[1]) >= 6 and len(f[9]) == 6:
                gps_time = datetime(
                    2000 + int(f[9][4:6]), int(f[9][2:4]), int(f[9][0:2]),
                    int(f[1][0:2]), int(f[1][2:4]), int(float(f[1][4:])), tzinfo=UTC,
                )
            return GpsFix(logger_time, "RMC", gps_time, lat, lon, None, valid, ok)
        if f[0].endswith("GGA"):
            valid = f[6] not in ("", "0")
            lat = _dm_to_deg(f[2], f[3]) if valid else None
            lon = _dm_to_deg(f[4], f[5]) if valid else None
            return GpsFix(logger_time, "GGA", None, lat, lon, parse_float(f[9]), valid, ok)
    except (IndexError, ValueError):
        return None
    return None


# --------------------------------------------------------------------------- loading
def _load_data_file(path: Path, st: Station) -> None:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if not header:
            raise PackError(f"{path.name}: empty file")
        header = [h.strip() for h in header]
        ts_col = header.index("timestamp_utc") if "timestamp_utc" in header else 0
        st.channels = [h for i, h in enumerate(header) if i != ts_col and h]
        st.values = {c: [] for c in st.channels}
        col_of = {h: i for i, h in enumerate(header)}
        for row in reader:
            if not row or len(row) <= ts_col:
                st.skipped_rows += 1
                continue
            t = parse_ts(row[ts_col])
            if t is None:
                st.skipped_rows += 1
                continue
            st.times.append(t)
            for c in st.channels:
                i = col_of[c]
                st.values[c].append(parse_float(row[i]) if i < len(row) else None)


def _load_gps(path: Path) -> list[GpsFix]:
    fixes = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        fix = parse_gps_line(line)
        if fix is not None:
            fixes.append(fix)
    return fixes


def load_pack(pack: Path) -> list[Station]:
    """Read stations.csv + data/*.csv (+ gps/*.nmea if present). maintenance_log.md is never read."""
    pack = Path(pack)
    if not pack.is_dir():
        raise PackError(f"not a folder: {pack}")
    meta_path = pack / "stations.csv"
    if not meta_path.is_file():
        raise PackError(f"stations.csv not found in {pack}")
    if not (pack / "data").is_dir():
        raise PackError(f"data/ folder not found in {pack}")

    stations: list[Station] = []
    with meta_path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            sid = (row.get("station_id") or "").strip()
            if not sid:
                continue
            interval = parse_float(row.get("logger_interval_min"))
            st = Station(
                station_id=sid,
                name=(row.get("name") or "").strip(),
                lat=parse_float(row.get("lat")),
                lon=parse_float(row.get("lon")),
                elevation_m=parse_float(row.get("elevation_m")),
                interval_min=int(interval) if interval else None,
            )
            data_file = pack / "data" / f"{sid}.csv"
            if not data_file.is_file():
                _warn(f"{sid}: no data file, skipped")
                continue
            try:
                _load_data_file(data_file, st)
            except PackError as exc:
                _warn(f"{sid}: {exc}; station skipped")
                continue
            if not st.times:
                _warn(f"{sid}: no data rows; station skipped")
                continue
            if st.skipped_rows:
                _warn(f"{sid}: {st.skipped_rows} unreadable row(s) skipped")
            gps_file = pack / "gps" / f"{sid}.nmea"
            if gps_file.is_file():
                st.gps = _load_gps(gps_file)
            stations.append(st)
    if not stations:
        raise PackError("no stations with data found")
    return stations
