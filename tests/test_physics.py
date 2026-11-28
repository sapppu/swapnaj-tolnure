from datetime import datetime, timedelta, timezone

from qc import physics
from qc.load import Station

UTC = timezone.utc
T0 = datetime(2025, 3, 1, 0, 0, tzinfo=UTC)


def station(rh, start=T0, minutes=10):
    """Station with an rh_pct channel; other channels present but boring."""
    n = len(rh)
    return Station(
        station_id="X", name="", lat=None, lon=None, elevation_m=None,
        interval_min=10, channels=["temp_c", "rh_pct"], times=list(
            start + timedelta(minutes=i * minutes) for i in range(n)),
        values={"temp_c": [1.0] * n, "rh_pct": list(rh)},
    )


def rh_flags(st):
    return [f for f in physics.run([st]) if f.issue == "out_of_range"]


def test_over_limit_excluded_with_count_and_peak():
    st = station([50.0, 101.0, 105.0, 102.0, 40.0] + [50.0] * 20)
    (f,) = rh_flags(st)
    assert (f.channel, f.action) == ("rh_pct", "exclude")
    assert f.start == T0 + timedelta(minutes=10) and f.end == T0 + timedelta(minutes=30)
    assert "3 sample(s)" in f.note and "peak 105 pct" in f.note


def test_at_limit_exactly_is_not_flagged():
    assert rh_flags(station([100.0, 100.05, 100.0])) == []


def test_short_dip_under_limit_stays_in_one_window():
    # above, 2 h below (same episode), above again -> ONE window
    rh = [105.0] * 3 + [80.0] * 13 + [102.0] * 2          # dip 02:00-04:00
    st = station(rh)
    flags = rh_flags(st)
    assert len(flags) == 1
    assert flags[0].start == T0 and flags[0].end == T0 + timedelta(minutes=170)
    assert "5 sample(s)" in flags[0].note


def test_sustained_return_ends_the_episode():
    # above, then 13 h back in range, then above again -> two windows
    rh = [105.0] * 2 + [50.0] * 79 + [103.0] * 2           # 13 h under the limit
    flags = rh_flags(station(rh))
    assert len(flags) == 2
    assert all(f.action == "exclude" for f in flags)
    assert flags[1].start == T0 + timedelta(minutes=810)


def test_none_values_are_skipped_not_flagged():
    rh = [None, 105.0, None, 102.0]
    (f,) = rh_flags(station(rh))
    assert "2 sample(s)" in f.note


def test_no_rh_channel_means_no_flags():
    st = Station(station_id="X", name="", lat=None, lon=None, elevation_m=None,
                 interval_min=10, channels=["temp_c"], times=[T0],
                 values={"temp_c": [1.0]}, gps=[])
    assert physics.run([st]) == []
