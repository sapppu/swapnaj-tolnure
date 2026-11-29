from datetime import datetime, timedelta, timezone

from qc import evidence, structure
from qc.load import GpsFix, Station

UTC = timezone.utc
T0 = datetime(2025, 3, 1, 0, 0, tzinfo=UTC)


def station(times, interval_min=None):
    """A Station with one channel; times must be tz-aware UTC datetimes."""
    n = len(times)
    return Station(
        station_id="X", name="", lat=None, lon=None, elevation_m=None,
        interval_min=interval_min, channels=["temp_c"], times=list(times),
        values={"temp_c": [1.0] * n},
    )


def series(start=T0, count=6, minutes=10):
    return [start + timedelta(minutes=i * minutes) for i in range(count)]


def key(f):
    return (f.issue, f.action, f.start, f.end)


def test_duplicate_timestamp_flagged_once_per_run_and_corrected():
    ts = series()[:3] + [T0 + timedelta(minutes=30)] * 2 + series(T0 + timedelta(minutes=40), 2)
    flags = structure.run([station(ts, interval_min=10)])
    dups = [f for f in flags if f.issue == "duplicate"]
    assert len(dups) == 1
    f = dups[0]
    assert (f.action, f.channel) == ("correct", "all")
    assert f.start == T0 + timedelta(minutes=30) and f.end == T0 + timedelta(minutes=30)
    assert "1 extra copy" in f.note


def test_far_apart_duplicates_are_separate_rows():
    ts = series()[:3] + [T0 + timedelta(minutes=30)] * 2 + series(T0 + timedelta(minutes=40), 3) \
        + [T0 + timedelta(minutes=80)] * 3
    flags = [f for f in structure.run([station(ts, 10)]) if f.issue == "duplicate"]
    assert len(flags) == 2
    assert all(f.action == "correct" for f in flags)


def test_gap_flags_missing_samples_not_good_rows():
    ts = series()[:4] + series(T0 + timedelta(minutes=70), 2)   # 30 min of missing data
    flags = [f for f in structure.run([station(ts, 10)]) if f.issue == "gap"]
    assert len(flags) == 1
    f = flags[0]
    # good rows 00:30 and 01:00 are NOT in the window; the three missing are
    assert (f.start, f.end) == (T0 + timedelta(minutes=40), T0 + timedelta(minutes=60))
    assert f.action == "keep" and "missing" in f.note


def test_gap_at_limit_exactly_is_not_flagged():
    ts = series()[:4] + series(T0 + timedelta(minutes=60), 2)   # gap == 30 min limit
    assert [f for f in structure.run([station(ts, 10)]) if f.issue == "gap"] == []


def test_gap_window_reaches_file_end():
    ts = series()[:3]
    flags = [f for f in structure.run([station(ts, 10)]) if f.issue == "gap"]
    assert flags == []  # no successor row -> not a gap, just a short record


def _gps_station(lat, lon, gps_lat, gps_lon):
    ts = series(count=20)
    st = station(ts, 10)
    st.lat, st.lon = lat, lon
    st.gps = [GpsFix(logger_time=t, kind="RMC",
                     gps_time=t, lat=gps_lat, lon=gps_lon, alt_m=None,
                     valid=True, checksum_ok=True) for t in ts]
    return st


def test_metadata_mismatch_is_kept_for_a_survey():
    st = _gps_station(39.50, -105.00, 39.75, -105.00)
    flags = [f for f in structure.run([st]) if f.issue == "metadata_mismatch"]
    assert len(flags) == 1
    f = flags[0]
    assert (f.channel, f.action) == ("metadata", "keep")
    assert "0.250 deg" in f.note and "site survey" in f.note


def test_metadata_within_gps_scatter_is_not_flagged():
    st = _gps_station(39.7500, -105.0000, 39.75005, -105.00005)
    assert [f for f in structure.run([st]) if f.issue == "metadata_mismatch"] == []


def test_decreasing_timestamps_corrected_by_sort():
    ts = series()[:3] + [T0 + timedelta(minutes=10), T0 + timedelta(minutes=50), T0 + timedelta(minutes=30)] \
        + series(T0 + timedelta(minutes=60), 2)
    flags = [f for f in structure.run([station(ts, 10)]) if f.issue == "out_of_order"]
    assert len(flags) == 1
    f = flags[0]
    assert (f.action, f.channel) == ("correct", "all")
    assert f.start == T0 + timedelta(minutes=10) and f.end == T0 + timedelta(minutes=50)
    assert "sort" in f.note


def test_inversion_at_a_duplicate_join_is_folded_into_the_duplicate_row():
    # the duplicate block is appended after the record: one inversion at its start
    ts = series(count=6) + series(count=6)
    flags = structure.run([station(ts, 10)])
    assert [f for f in flags if f.issue == "out_of_order"] == []
    (dup,) = [f for f in flags if f.issue == "duplicate"]
    assert "1 timestamp inversion at the join folded in" in dup.note


def test_clock_shifted_station_has_no_duplicate_or_out_of_order_rows():
    from qc import clock
    from qc.load import GpsFix
    ts = series(count=1200)
    st = station(ts, 10)
    for i in range(600, len(ts)):            # clock falls back 6 h at the midpoint
        st.times[i] -= timedelta(hours=6)
    st.gps = [GpsFix(logger_time=st.times[i], kind="RMC",
                     gps_time=ts[i], lat=40.0, lon=-105.0, alt_m=None,
                     valid=True, checksum_ok=True)
              for i in range(0, len(st.times), 6)]
    known = clock.run([st])
    flags = structure.run([st], known)
    assert not [f for f in flags if f.issue in ("duplicate", "out_of_order")]
    assert known and "folded into this row" in known[0].note


def test_cadence_inferred_when_interval_missing():
    ts = series()[:4] + series(T0 + timedelta(minutes=70), 2)
    flags = [f for f in structure.run([station(ts, interval_min=None)]) if f.issue == "gap"]
    assert len(flags) == 1 and (flags[0].start, flags[0].end) == \
        (T0 + timedelta(minutes=40), T0 + timedelta(minutes=60))


def test_all_windows_have_both_timestamps_utc(tmp_path):
    ts = series()[:3] + [T0 + timedelta(minutes=20)] * 2 + series(T0 + timedelta(minutes=80), 3)
    flags = evidence.merge(structure.run([station(ts, 10)]))
    evidence.write_flags(flags, tmp_path / "flags.csv")
    lines = (tmp_path / "flags.csv").read_text().splitlines()
    assert len(lines) > 1
    for row in lines[1:]:
        parts = row.split(",")
        assert parts[2] and parts[3] and "T" not in parts[2] and "Z" not in parts[3]
        for p in (parts[2], parts[3]):
            datetime.strptime(p, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
