"""Build a derivative pack with known injected faults.

Every mutation copies the source pack first and returns a metadata dict describing
what was injected.  Tests import these functions, run the unmodified `check.py` on
the copy, and assert on the returned metadata.  No station id is hardcoded: each
mutation takes an index into stations.csv and resolves the id at run time.

Usage: python tests/mutate_pack.py <pack_dir> <out_dir> [mutation] [station_index]
"""
from __future__ import annotations

import csv
import json
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path


def copy_pack(src: Path, dst: Path) -> Path:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def station_ids(pack: Path) -> list[str]:
    with (Path(pack) / "stations.csv").open(newline="", encoding="utf-8-sig") as fh:
        return [(row.get("station_id") or "").strip() for row in csv.DictReader(fh)]


def _data_path(pack: Path, sid: str) -> Path:
    return Path(pack) / "data" / f"{sid}.csv"


def _read_data(pack: Path, sid: str):
    with _data_path(pack, sid).open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        rows = list(reader)
    return header, rows


def _write_data(pack: Path, sid: str, header, rows) -> None:
    with _data_path(pack, sid).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def _parse_ts(text: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            pass
    raise ValueError(f"bad timestamp: {text!r}")


def _fmt_ts(t: datetime, with_seconds: bool = False) -> str:
    return t.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")


def _at(pack: Path, station_idx: int, fraction: float = 0.70) -> datetime:
    sid = station_ids(pack)[station_idx]
    _header, rows = _read_data(pack, sid)
    i = max(1, min(len(rows) - 1, int(len(rows) * fraction)))
    return _parse_ts(rows[i][0])


def _col(header: list[str], channel: str) -> int:
    try:
        return header.index(channel)
    except ValueError as exc:
        raise KeyError(f"channel {channel!r} not in {header!r}") from exc


def shift_step(src: Path, dst: Path, station_idx: int, channel: str = "pressure_hpa",
               at: datetime | None = None, delta: float = 12.0) -> dict:
    """Add `delta` to `channel` from `at` onward (pressure step)."""
    pack = copy_pack(Path(src), Path(dst))
    sid = station_ids(pack)[station_idx]
    header, rows = _read_data(pack, sid)
    ci = _col(header, channel)
    when = at or _at(pack, station_idx)
    for row in rows:
        if _parse_ts(row[0]) >= when and row[ci].strip():
            row[ci] = f"{float(row[ci]) + delta:.1f}"
    _write_data(pack, sid, header, rows)
    return {"mutation": "shift_step", "station_id": sid, "station_index": station_idx,
            "channel": channel, "at": _fmt_ts(when), "delta": delta,
            "issue": "step", "action": "correct"}


def plant_flatline(src: Path, dst: Path, station_idx: int, channel: str = "temp_c",
                   at: datetime | None = None, n: int = 36) -> dict:
    """Repeat the value at `at` for `n` samples (at least 18)."""
    pack = copy_pack(Path(src), Path(dst))
    sid = station_ids(pack)[station_idx]
    header, rows = _read_data(pack, sid)
    ci = _col(header, channel)
    when = at or _at(pack, station_idx)
    start = next((i for i, row in enumerate(rows)
                  if _parse_ts(row[0]) >= when and row[ci].strip()), None)
    if start is None:
        raise ValueError("no numeric row at or after the requested time")
    # start on a value change so the flatline detector reports the intended edge
    while start + n < len(rows):
        prev = rows[start - 1][ci].strip() if start else ""
        if prev != rows[start][ci].strip():
            break
        start += 1
    value = rows[start][ci].strip()
    for k in range(start, min(start + n, len(rows))):
        rows[k][ci] = value
    _write_data(pack, sid, header, rows)
    end = _parse_ts(rows[min(start + n, len(rows)) - 1][0])
    return {"mutation": "plant_flatline", "station_id": sid, "station_index": station_idx,
            "channel": channel, "at": _fmt_ts(_parse_ts(rows[start][0])),
            "end": _fmt_ts(end), "n": min(n, len(rows) - start), "value": float(value),
            "issue": "flatline", "action": "exclude"}


def duplicate_day(src: Path, dst: Path, station_idx: int, day: str | None = None) -> dict:
    """Append every row belonging to one calendar day at the end of the file."""
    pack = copy_pack(Path(src), Path(dst))
    sid = station_ids(pack)[station_idx]
    path = _data_path(pack, sid)
    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines(keepends=True)
    if not lines:
        raise ValueError("empty data file")
    groups: dict[str, list[str]] = defaultdict(list)
    for line in lines[1:]:
        if not line.strip():
            continue
        groups[line.split(",", 1)[0][:10]].append(line)
    days = sorted(groups)
    if not days:
        raise ValueError("no data rows")
    chosen = day or days[len(days) // 2]
    block = groups[chosen]
    if not block:
        raise ValueError(f"day {chosen} has no rows")
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text + "".join(block), encoding="utf-8")
    first = _parse_ts(block[0].split(",", 1)[0])
    last = _parse_ts(block[-1].split(",", 1)[0])
    return {"mutation": "duplicate_day", "station_id": sid, "station_index": station_idx,
            "day": chosen, "at": _fmt_ts(first), "end": _fmt_ts(last), "n": len(block),
            "issue": "duplicate", "action": "correct"}


def scale_channel(src: Path, dst: Path, station_idx: int, channel: str = "wind_kmh",
                  at: datetime | None = None, factor: float = 2.5) -> dict:
    """Multiply `channel` by `factor` from `at` onward (wind scale)."""
    pack = copy_pack(Path(src), Path(dst))
    sid = station_ids(pack)[station_idx]
    header, rows = _read_data(pack, sid)
    ci = _col(header, channel)
    when = at or _at(pack, station_idx)
    for row in rows:
        if _parse_ts(row[0]) >= when and row[ci].strip():
            row[ci] = f"{float(row[ci]) * factor:.1f}"
    _write_data(pack, sid, header, rows)
    return {"mutation": "scale_channel", "station_id": sid, "station_index": station_idx,
            "channel": channel, "at": _fmt_ts(when), "factor": factor,
            "issue": "scale_error", "action": "correct"}


def rename_stations(src: Path, dst: Path) -> dict:
    """Rename every id in stations.csv and the data/gps filenames."""
    pack = copy_pack(Path(src), Path(dst))
    old = station_ids(pack)
    prefix = "MUT"
    while any(sid.startswith(prefix) for sid in old):
        prefix += "X"
    mapping = {sid: f"{prefix}{i:02d}" for i, sid in enumerate(old, 1)}
    csv_path = pack / "stations.csv"
    with csv_path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames or []
        rows = list(reader)
    for row in rows:
        row["station_id"] = mapping.get((row.get("station_id") or "").strip(), row["station_id"])
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    for sid, new_sid in mapping.items():
        for folder, suffix in (("data", ".csv"), ("gps", ".nmea")):
            old_path = pack / folder / f"{sid}{suffix}"
            if old_path.exists():
                old_path.rename(pack / folder / f"{new_sid}{suffix}")
    return {"mutation": "rename_stations", "mapping": mapping,
            "inverse": {v: k for k, v in mapping.items()}}


def delete_log(src: Path, dst: Path) -> dict:
    """Copy the pack and remove maintenance_log.md; the checker must not read it."""
    pack = copy_pack(Path(src), Path(dst))
    log = pack / "maintenance_log.md"
    if log.exists():
        log.unlink()
    return {"mutation": "delete_log", "removed": "maintenance_log.md"}


def shift_clock(src: Path, dst: Path, station_idx: int, at: datetime | None = None,
                offset_hours: int = -3) -> dict:
    """Make one station log `offset_hours` from true UTC from `at` onward.

    The data stamps move; the GPS first column (logger time) moves with them,
    while the NMEA sentence keeps the true GPS time.  That is exactly the
    evidence the clock detector is supposed to see.
    """
    pack = copy_pack(Path(src), Path(dst))
    sid = station_ids(pack)[station_idx]
    header, rows = _read_data(pack, sid)
    when = at or _at(pack, station_idx)
    for row in rows:
        t = _parse_ts(row[0])
        if t >= when:
            row[0] = _fmt_ts(t + timedelta(hours=offset_hours))
    _write_data(pack, sid, header, rows)
    gps = pack / "gps" / f"{sid}.nmea"
    if gps.exists():
        out = []
        for line in gps.read_text(encoding="utf-8", errors="replace").splitlines():
            stamp, sep, sentence = line.partition(",")
            if not sep:
                out.append(line)
                continue
            try:
                t = _parse_ts(stamp)
            except ValueError:
                out.append(line)
                continue
            if t >= when:
                seconds = stamp.count(":") == 2
                stamp = _fmt_ts(t + timedelta(hours=offset_hours), with_seconds=seconds)
            out.append(stamp + sep + sentence)
        gps.write_text("\n".join(out) + "\n", encoding="utf-8")
    return {"mutation": "shift_clock", "station_id": sid, "station_index": station_idx,
            "at": _fmt_ts(when), "offset_hours": offset_hours,
            "issue": "clock_offset", "action": "correct"}


MUTATIONS = {
    "shift_step": shift_step,
    "plant_flatline": plant_flatline,
    "duplicate_day": duplicate_day,
    "scale_channel": scale_channel,
    "rename_stations": rename_stations,
    "delete_log": delete_log,
    "shift_clock": shift_clock,
}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst = Path(argv[0]), Path(argv[1])
    if len(argv) == 2:
        copy_pack(src, dst)
        print("copied; choose a mutation to inject")
        return 0
    name = argv[2]
    if name not in MUTATIONS:
        print(f"unknown mutation {name!r}; choose {sorted(MUTATIONS)}", file=sys.stderr)
        return 2
    kwargs = {}
    if name in {"shift_step", "plant_flatline", "duplicate_day",
                "scale_channel", "shift_clock"}:
        kwargs["station_idx"] = int(argv[3]) if len(argv) > 3 else 0
    meta = MUTATIONS[name](src, dst, **kwargs)
    print(json.dumps(meta, default=str, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
