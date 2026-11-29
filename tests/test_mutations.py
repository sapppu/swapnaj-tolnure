"""End-to-end mutation tests.

Each test copies pack/, injects one fault, and runs the unmodified check.py in a
clean working directory.  The mutation functions return what they injected;
the tests assert that the checker found that fault and left originally healthy
stations alone.  Station indices are chosen from the baseline flags at run time,
never written as Sxx ids.
"""
from __future__ import annotations

import csv
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import mutate_pack as mutations


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "pack"
CHECK = ROOT / "check.py"

pytestmark = pytest.mark.skipif(
    not PACK.is_dir(), reason="real data pack is absent; mutation tests need pack/"
)


def _read_flags(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _run(pack: Path, cwd: Path) -> tuple[list[dict], bytes]:
    cwd.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, str(CHECK), str(pack)],
        cwd=cwd, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, f"check.py failed for {pack}:\n{proc.stdout}\n{proc.stderr}"
    path = cwd / "flags.csv"
    return _read_flags(path), path.read_bytes()


@pytest.fixture(scope="session")
def baseline(tmp_path_factory):
    cwd = tmp_path_factory.mktemp("baseline")
    return _run(PACK, cwd)


def _faulted(rows: list[dict]) -> set[str]:
    """Stations with a real fault row; weather keeps are not faults."""
    return {row["station_id"] for row in rows if row["action"] != "keep"}


def _pick_station(ids: list[str], rows: list[dict], channel: str,
                  avoid: str | None = None) -> tuple[int, str]:
    """Pick a station with an existing fault and no flags on `channel`.

    Choosing a faulted station keeps the comparison stable: injecting a new
    fault does not add unrelated keep rows.  This is a runtime choice: the index
    comes from the baseline, not from an Sxx literal.
    """
    bad = _faulted(rows)
    for idx, sid in enumerate(ids):
        if sid not in bad:
            continue
        flags = [r for r in rows if r["station_id"] == sid and r["channel"] == channel]
        if avoid is not None and any(r["issue"] == avoid for r in flags):
            continue
        if avoid is None and flags:
            continue
        return idx, sid
    raise AssertionError(f"no suitable station for {channel!r}")


def _healthy(ids: list[str], rows: list[dict]) -> set[str]:
    flagged = _faulted(rows)
    return {sid for sid in ids if sid not in flagged}


def _assert_healthy_untouched(rows: list[dict], healthy: set[str]) -> None:
    bad = [r for r in rows if r["station_id"] in healthy and r["issue"] != "common_mode"]
    assert not bad, f"new flags on healthy stations: {bad}"


def _dt(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M")


def _any_dt(text: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    raise ValueError(text)


def _gps_logger_follows_true_time(pack: Path, sid: str, offset_hours: int) -> bool:
    """At least one RMC sentence whose logger column is true time + offset."""
    path = pack / "gps" / f"{sid}.nmea"
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stamp, sep, sentence = line.partition(",")
        if not sep or not sentence.startswith("$GPRMC"):
            continue
        fields = sentence.split(",")
        if len(fields) < 10 or len(fields[1]) < 6 or len(fields[9]) < 6:
            continue
        try:
            logger = _any_dt(stamp)
            true = datetime.strptime(fields[9] + fields[1][:6], "%d%m%y%H%M%S")
        except ValueError:
            continue
        if abs((logger - (true + timedelta(hours=offset_hours))).total_seconds()) <= 2:
            return True
    return False


def _near(actual: str, expected: str, minutes: int = 60) -> bool:
    return abs(_dt(actual) - _dt(expected)) <= timedelta(minutes=minutes)


def _one(rows: list[dict], sid: str, channel: str, issue: str) -> dict:
    found = [r for r in rows if r["station_id"] == sid and r["channel"] == channel
             and r["issue"] == issue]
    assert found, f"missing {issue} on {sid}/{channel}; got {rows}"
    return found[0]


def _size_from_note(note: str, pattern: str) -> float:
    match = re.search(pattern, note)
    assert match, f"no measured number in note: {note!r}"
    return float(match.group(1))


def test_shift_step_is_found_on_a_faulted_but_previously_clean_channel(baseline, tmp_path):
    base, _ = baseline
    ids = mutations.station_ids(PACK)
    idx, sid = _pick_station(ids, base, "pressure_hpa", avoid="step")
    pack = tmp_path / "pack"
    meta = mutations.shift_step(PACK, pack, idx, channel="pressure_hpa", delta=12.0)
    rows, _ = _run(pack, tmp_path / "run")
    flag = _one(rows, sid, "pressure_hpa", "step")
    assert _near(flag["start_utc"], meta["at"], 30), flag
    measured = _size_from_note(flag["note"], r"level shifts ([+-]\d+(?:\.\d+)?) hPa")
    assert abs(abs(measured) - meta["delta"]) <= 1.0, (measured, meta)
    _assert_healthy_untouched(rows, _healthy(ids, base))


def test_planted_flatline_is_found_with_the_right_run(baseline, tmp_path):
    base, _ = baseline
    ids = mutations.station_ids(PACK)
    idx, sid = _pick_station(ids, base, "temp_c")
    pack = tmp_path / "pack"
    meta = mutations.plant_flatline(PACK, pack, idx, channel="temp_c", n=36)
    rows, _ = _run(pack, tmp_path / "run")
    flag = _one(rows, sid, "temp_c", "flatline")
    assert flag["start_utc"] == meta["at"], (flag, meta)
    assert flag["end_utc"] == meta["end"], (flag, meta)
    count = int(_size_from_note(flag["note"], r"for (\d+) consecutive"))
    assert count == meta["n"], (count, meta)
    _assert_healthy_untouched(rows, _healthy(ids, base))


def test_appended_day_is_flagged_as_a_duplicate(baseline, tmp_path):
    base, _ = baseline
    ids = mutations.station_ids(PACK)
    idx, sid = _pick_station(ids, base, "all", avoid="duplicate")
    pack = tmp_path / "pack"
    meta = mutations.duplicate_day(PACK, pack, idx)
    rows, _ = _run(pack, tmp_path / "run")
    flag = _one(rows, sid, "all", "duplicate")
    assert flag["start_utc"] == meta["at"], (flag, meta)
    assert flag["end_utc"] == meta["end"], (flag, meta)
    count = int(_size_from_note(flag["note"], r"(\d+) extra copies"))
    assert count == meta["n"], (count, meta)
    _assert_healthy_untouched(rows, _healthy(ids, base))


def test_scaled_wind_channel_is_found(baseline, tmp_path):
    base, _ = baseline
    ids = mutations.station_ids(PACK)
    idx, sid = _pick_station(ids, base, "wind_kmh")
    pack = tmp_path / "pack"
    meta = mutations.scale_channel(PACK, pack, idx, channel="wind_kmh", factor=2.5)
    rows, _ = _run(pack, tmp_path / "run")
    flag = _one(rows, sid, "wind_kmh", "scale_error")
    assert _near(flag["start_utc"], meta["at"], 90), (flag, meta)
    pre, post = map(float, re.search(
        r"wind ratio to neighbours ([\d.]+) -> ([\d.]+)", flag["note"]).groups())
    assert abs((post / pre) / meta["factor"] - 1.0) <= 0.5, (pre, post, meta)
    _assert_healthy_untouched(rows, _healthy(ids, base))


def test_clock_step_is_found_and_gps_records_the_true_time(baseline, tmp_path):
    base, _ = baseline
    ids = mutations.station_ids(PACK)
    idx, sid = _pick_station(ids, base, "all", avoid="clock_offset")
    pack = tmp_path / "pack"
    meta = mutations.shift_clock(PACK, pack, idx, offset_hours=-3)
    rows, _ = _run(pack, tmp_path / "run")
    flag = _one(rows, sid, "all", "clock_offset")
    assert _near(flag["start_utc"], meta["at"], 30), (flag, meta)
    assert "+3 h" in flag["note"], flag
    assert _gps_logger_follows_true_time(pack, sid, meta["offset_hours"])
    # the backward clock step also creates duplicates and an inversion; both are
    # folded into the clock row, not emitted as separate structural rows
    assert "folded into this row" in flag["note"]
    assert not [r for r in rows
                if r["station_id"] == sid and r["issue"] in ("duplicate", "out_of_order")]
    _assert_healthy_untouched(rows, _healthy(ids, base))


def test_rename_stations_changes_only_the_ids(baseline, tmp_path):
    base, _ = baseline
    ids = mutations.station_ids(PACK)
    pack = tmp_path / "pack"
    meta = mutations.rename_stations(PACK, pack)
    rows, _ = _run(pack, tmp_path / "run")
    inverse = meta["inverse"]
    mapped = []
    for row in rows:
        row = dict(row)
        row["station_id"] = inverse.get(row["station_id"], row["station_id"])
        mapped.append(row)
    key = lambda r: (r["station_id"], r["channel"], r["start_utc"], r["end_utc"],
                     r["issue"], r["action"], r["note"])
    assert Counter(map(key, mapped)) == Counter(map(key, base)), "renaming changed a flag"
    expected_ids = {meta["mapping"][sid] for sid in ids}
    assert {r["station_id"] for r in rows} == expected_ids


def test_delete_log_is_not_read(baseline, tmp_path):
    base, base_bytes = baseline
    pack = tmp_path / "pack"
    meta = mutations.delete_log(PACK, pack)
    rows, raw = _run(pack, tmp_path / "run")
    assert meta["removed"] == "maintenance_log.md"
    assert raw == base_bytes, "removing maintenance_log.md changed flags.csv"
    assert rows == base
