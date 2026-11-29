from datetime import datetime, timedelta, timezone

from qc import clock, working
from qc.load import GpsFix, Station

UTC = timezone.utc
T0 = datetime(2025, 3, 1, 0, 0, tzinfo=UTC)
N_ROWS = 10 * 144                       # ten days at 10-minute cadence
TRUE_TIMES = [T0 + timedelta(minutes=i * 10) for i in range(N_ROWS)]


def station(every_min=10, stamp_shift_before=0.0, stamp_shift_after=0.0, shift_at=None):
    """Station whose rows are stamped wrong by `stamp_shift_*` hours.

    True sampling every `every_min` minutes; `shift_at` = index where the clock
    changes (default: half the record). GPS fixes hourly, attached to the true
    instants so GPS-minus-logger measures the wrongness of the stamps.
    """
    shift_at = N_ROWS // 2 if shift_at is None else shift_at
    st = Station(station_id="X", name="", lat=None, lon=None, elevation_m=None,
                 interval_min=every_min, channels=["temp_c"], times=[], gps=[])
    for i, true_t in enumerate(TRUE_TIMES[::every_min // 10]):
        idx = i * (every_min // 10)
        shift = stamp_shift_before if idx < shift_at else stamp_shift_after
        st.times.append(true_t - timedelta(hours=shift) if shift else true_t)
    st.values = {"temp_c": [1.0] * len(st.times)}
    step = 6 if every_min == 10 else 1
    st.gps = [GpsFix(logger_time=st.times[i], kind="RMC", gps_time=TRUE_TIMES[i],
                     lat=40.0, lon=-105.0, alt_m=None, valid=True, checksum_ok=True)
              for i in range(0, len(st.times), step)]
    return st


def run_rules(st):
    return clock.run([st])


def test_healthy_station_not_flagged():
    assert run_rules(station()) == []


def test_six_hour_offset_corrected():
    # logger fell back to local (UTC-6): stamps run 6 h behind true time
    st = station(stamp_shift_after=6.0)
    (f,) = run_rules(st)
    assert (f.channel, f.action, f.issue) == ("all", "correct", "clock_offset")
    assert "+6 h" in f.note
    # window is in CORRECTED time: first shifted stamp +6 h ...
    first_shifted_stamp = st.times[N_ROWS // 2]
    assert f.start == first_shifted_stamp + timedelta(hours=6)
    assert f.end == st.times[-1] + timedelta(hours=6)


def test_non_whole_hour_offset_not_flagged():
    st = station(stamp_shift_after=6.0)
    for fix in st.gps:                      # 3 h 47 min: not near any whole hour
        fix.gps_time = fix.logger_time + timedelta(hours=3, minutes=47)
    assert run_rules(st) == []


def test_too_few_fixes_not_flagged():
    st = station(stamp_shift_after=6.0)
    st.gps = st.gps[:20]                    # 20 fixes, rule wants 100
    assert run_rules(st) == []


def test_offset_measured_from_fixes():
    st = station(stamp_shift_after=-2.0)    # logger 2 h ahead: gps - logger = -2 h
    (f,) = run_rules(st)
    assert "-2 h" in f.note


def test_duplicate_count_in_note():
    # stamps of the shifted half collide with identical stamps of the first half
    st = station(stamp_shift_after=6.0)
    (f,) = run_rules(st)
    assert "duplicate timestamp(s)" in f.note


def test_station_without_gps_not_flagged():
    st = station()
    st.gps = []
    assert run_rules(st) == []


def test_revert_does_not_shift_healthy_tail():
    # 0 h -> +6 h -> 0 h. The final healthy regime has only 33 GPS fixes, below
    # min_samples, but it still proves where the wrong-clock window ends.
    n_rows = 3600
    revert_at, recover_at = 1200, 3400
    true_times = [T0 + timedelta(minutes=10 * i) for i in range(n_rows)]
    times = [t - timedelta(hours=6) if revert_at <= i < recover_at else t
             for i, t in enumerate(true_times)]
    st = Station(station_id="X", name="", lat=None, lon=None, elevation_m=None,
                 interval_min=10, channels=["temp_c"], times=times,
                 values={"temp_c": [1.0] * n_rows}, gps=[])
    st.gps = [GpsFix(logger_time=times[i], kind="RMC", gps_time=true_times[i],
                     lat=40.0, lon=-105.0, alt_m=None, valid=True, checksum_ok=True)
              for i in range(0, n_rows, 6)]

    assert clock.shifts(st) == [(revert_at, recover_at - 1, 6 * 3600)]
    corrected = working.build([st])[0]
    assert corrected.times[revert_at:recover_at] == true_times[revert_at:recover_at]
    assert corrected.times[recover_at:] == times[recover_at:]
