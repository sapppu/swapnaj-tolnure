import csv
from datetime import datetime, timedelta, timezone

import pytest

from qc import evidence
from qc.evidence import Flag

T0 = datetime(2025, 3, 1, 0, 0, tzinfo=timezone.utc)


def flag(start=0, end=0, **kw):
    base = dict(station_id="X", channel="temp_c", start=T0 + timedelta(minutes=start),
                end=T0 + timedelta(minutes=end), issue="flatline", action="exclude", note="evidence")
    base.update(kw)
    return Flag(**base)


def test_format_has_no_T_or_Z_and_header_is_exact(tmp_path):
    out = tmp_path / "flags.csv"
    evidence.write_flags([flag(10, 30)], out, {"temp_c"})
    rows = list(csv.reader(out.open()))
    assert rows[0] == ["station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"]
    assert rows[1][2:4] == ["2025-03-01 00:10", "2025-03-01 00:30"]


def test_header_only_when_no_flags(tmp_path):
    out = tmp_path / "flags.csv"
    assert evidence.write_flags([], out) == 0
    assert len(out.read_text().splitlines()) == 1


@pytest.mark.parametrize("bad", [dict(action="drop"), dict(channel="temperature"),
                                 dict(start=20, end=10), dict(note="")])
def test_invalid_flags_rejected(tmp_path, bad):
    with pytest.raises(ValueError):
        evidence.write_flags([flag(**({"start": 0, "end": 0} | bad))], tmp_path / "f.csv", {"temp_c"})


def test_merge_joins_adjacent_windows_only():
    merged = evidence.merge([flag(0, 0), flag(10, 10), flag(20, 20), flag(100, 100)])
    assert [(f.start, f.end) for f in merged] == [(T0, T0 + timedelta(minutes=20)),
                                                  (T0 + timedelta(minutes=100), T0 + timedelta(minutes=100))]


def test_merge_keeps_different_issues_apart():
    assert len(evidence.merge([flag(0, 0), flag(10, 10, issue="step")])) == 2


def test_more_specific_diagnosis_wins_overlapping_window():
    # same station+channel, overlapping windows: scale_error beats a generic step
    step = Flag(station_id="X", channel="wind_kmh", start=T0, end=T0 + timedelta(days=5),
                issue="step", action="correct", note="generic level shift")
    scale = Flag(station_id="X", channel="wind_kmh", start=T0 + timedelta(days=2),
                 end=T0 + timedelta(days=9), issue="scale_error", action="correct",
                 note="ratio 0.92 -> 0.24, x3.9 measured")
    kept = evidence.merge([step, scale])
    issues = [f.issue for f in kept]
    assert "scale_error" in issues and "step" not in issues


def test_non_overlapping_flags_are_both_kept():
    step = Flag(station_id="X", channel="wind_kmh", start=T0, end=T0 + timedelta(days=1),
                issue="step", action="correct", note="generic level shift")
    scale = Flag(station_id="X", channel="wind_kmh", start=T0 + timedelta(days=5),
                 end=T0 + timedelta(days=9), issue="scale_error", action="correct", note="ratio")
    kept = evidence.merge([step, scale])
    assert {f.issue for f in kept} == {"step", "scale_error"}


def test_common_mode_keep_survives_beside_a_real_fault():
    # weather context and a calibration fault are different statements; the keep
    # row must not hide the fault, and the fault must not hide the keep
    keep = Flag(station_id="X", channel="temp_c", start=T0 + timedelta(days=2),
                end=T0 + timedelta(days=2), issue="common_mode", action="keep",
                note="network cold snap")
    solar = Flag(station_id="X", channel="temp_c", start=T0,
                 end=T0 + timedelta(days=5), issue="solar_bias", action="exclude",
                 note="slope change")
    kept = evidence.merge([keep, solar])
    assert {f.issue for f in kept} == {"common_mode", "solar_bias"}


def test_different_channels_do_not_suppress_each_other():
    a = Flag(station_id="X", channel="wind_kmh", start=T0, end=T0 + timedelta(days=5),
             issue="step", action="correct", note="x")
    b = Flag(station_id="X", channel="temp_c", start=T0, end=T0 + timedelta(days=5),
             issue="scale_error", action="correct", note="y")
    kept = evidence.merge([a, b])
    assert {f.issue for f in kept} == {"step", "scale_error"}
