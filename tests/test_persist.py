import math
from datetime import datetime, timedelta, timezone

from qc import evidence, persist
from qc.load import Station

UTC = timezone.utc
T0 = datetime(2025, 3, 1, 0, 0, tzinfo=UTC)


def station(channels, interval_min=10):
    """channels: dict channel -> list of values (one per 10-min sample)."""
    n = len(next(iter(channels.values())))
    times = [T0 + timedelta(minutes=i * interval_min) for i in range(n)]
    return Station(station_id="X", name="", lat=None, lon=None, elevation_m=None,
                   interval_min=interval_min, channels=list(channels), times=times,
                   values={c: list(v) for c, v in channels.items()}, gps=[])


def flatline_flags(st):
    return [f for f in persist.run([st]) if f.issue == "flatline"]


def step_flags(*stations):
    return [f for f in persist.run(list(stations)) if f.issue == "step"]


def _peer(channels, n=4, sid="P"):
    """A healthy peer station with the same timestamps as the ones station() builds."""
    st = station(channels)
    st.station_id = f"{sid}{n}"
    return st


# ----------------------------------------------------------------- flatline
def test_frozen_channel_flagged_as_flatline():
    rh = [50.0, 51.0, 49.0] + [6.5] * 20 + [10.0, 11.0]
    (f,) = flatline_flags(station({"temp_c": rh}))
    assert (f.channel, f.action) == ("temp_c", "exclude")
    assert f.start == T0 + timedelta(minutes=30)
    assert f.end == T0 + timedelta(minutes=220)
    assert "20 consecutive" in f.note and "6.5" in f.note


def test_natural_zero_run_in_rain_is_not_flagged():
    st = station({"rain_mm": [0.0] * 40})
    assert flatline_flags(st) == []


def _rain_pack(target, peer_values):
    t = station({"rain_mm": target})
    t.station_id = "X"
    peers = []
    for k, vals in enumerate(peer_values):
        p = station({"rain_mm": list(vals)})
        p.station_id = f"P{k}"
        peers.append(p)
    return [t, *peers]


def test_short_resolution_capped_rain_run_with_wet_peers_not_flagged():
    n = 60
    target = [0.0] * 10 + [0.2] * 19 + [0.0] * (n - 29)
    wet_peer = [0.4 if i % 3 == 0 else 0.0 for i in range(n)]
    flags = persist.run(_rain_pack(target, [wet_peer] * 3))
    assert [f for f in flags if f.issue == "flatline"] == []


def test_same_resolution_capped_run_is_flagged_when_the_network_is_dry():
    n = 60
    target = [0.0] * 10 + [0.2] * 19 + [0.0] * (n - 29)
    flags = persist.run(_rain_pack(target, [[0.0] * n] * 3))
    (f,) = [f for f in flags if f.issue == "flatline"]
    assert f.channel == "rain_mm" and "0.2" in f.note


def test_long_rain_run_at_the_resolution_is_still_flagged():
    n = 80
    target = [0.0] * 10 + [0.2] * 40 + [0.0] * (n - 50)
    wet_peer = [0.4 if i % 3 == 0 else 0.0 for i in range(n)]
    flags = persist.run(_rain_pack(target, [wet_peer] * 3))
    assert [f for f in flags if f.issue == "flatline"]


def test_zero_run_in_ghi_not_flagged_but_stuck_nonzero_is():
    st = station({"ghi_wm2": [0.0] * 40})
    assert flatline_flags(st) == []
    st = station({"ghi_wm2": [0.0] * 20 + [15.0] * 20})
    (f,) = flatline_flags(st)
    assert f.channel == "ghi_wm2" and "15" in f.note and startTime(f) == T0 + timedelta(minutes=200)


def startTime(f):
    return f.start


def test_short_runs_not_flagged():
    st = station({"temp_c": [6.5] * 10 + [7.0] * 10})
    assert flatline_flags(st) == []


def test_wind_dir_runs_exempt():
    st = station({"wind_dir_deg": [270.0] * 40})
    assert flatline_flags(st) == []


def test_run_at_half_the_network_is_suppressed():
    # an identical run at 2 of 3 stations = weather; at 1 of 3 = a fault
    val = [10.0] * 3 + [42.0] * 20 + [11.0] * 2
    ch = {"temp_c": val}
    solo = flatline_flags(station(ch))[0]
    st2, st3 = station(ch), station(ch)
    st2.station_id = st3.station_id = "Y"
    group = persist.run([station(ch), st2, st3])
    assert any(f.issue == "flatline" for f in persist.run([station(ch)]))
    assert not [f for f in group if f.issue == "flatline"]


def test_flatline_inside_excluded_window_not_reported_twice():
    st = station({"rh_pct": [50.0] * 3 + [104.0] * 20 + [60.0]})
    known = [evidence.Flag(station_id="X", channel="rh_pct",
                           start=T0 + timedelta(minutes=20), end=T0 + timedelta(minutes=220),
                           issue="out_of_range", action="exclude", note="saturation")]
    assert flatline_flags(st) != []
    assert [f for f in persist.run([st], known) if f.issue == "flatline"] == []


# ---------------------------------------------------------------- sentinels
def test_isolated_samples_are_corrected_one_row_each():
    n = 8 * 144
    vals = [10.0 + 3.0 * math.sin(2 * math.pi * i / 144) for i in range(n)]
    vals[300] = -40.0
    vals[700] = 85.0
    sents = [f for f in persist.run([station({"temp_c": vals})]) if f.issue == "sentinel"]
    assert len(sents) == 2
    assert {f.action for f in sents} == {"correct"}
    assert all(f.start == f.end for f in sents)
    assert any("-40" in f.note and "between" in f.note for f in sents)
    assert any("85" in f.note and "band" in f.note for f in sents)


def test_healthy_station_has_no_sentinel():
    n = 8 * 144
    vals = [10.0 + 3.0 * math.sin(2 * math.pi * i / 144) + 0.2 * math.sin(i / 7)
            for i in range(n)]
    assert [f for f in persist.run([station({"temp_c": vals})])
            if f.issue == "sentinel"] == []


def test_sentinel_already_excluded_is_not_reported_twice():
    n = 8 * 144
    vals = [10.0 + 3.0 * math.sin(2 * math.pi * i / 144) for i in range(n)]
    vals[300] = -40.0
    known = [evidence.Flag(station_id="X", channel="temp_c",
                           start=T0 + timedelta(minutes=3000),
                           end=T0 + timedelta(minutes=3000),
                           issue="out_of_range", action="exclude", note="bad row")]
    assert [f for f in persist.run([station({"temp_c": vals})], known)
            if f.issue == "sentinel"] == []


def test_direction_wrap_is_not_a_sentinel():
    n = 8 * 144
    vals = [(350.0 if i % 20 < 10 else 10.0) for i in range(n)]
    assert [f for f in persist.run([station({"wind_dir_deg": vals})])
            if f.issue == "sentinel"] == []


def test_direction_sentinel_is_still_caught():
    n = 8 * 144
    vals = [(0.0 if i % 20 < 10 else 10.0) for i in range(n)]
    vals[300] = 180.0
    (f,) = [f for f in persist.run([station({"wind_dir_deg": vals})])
            if f.issue == "sentinel"]
    assert f.action == "correct" and "180" in f.note


# --------------------------------------------------------------------- step
def _offset_series(base=10.0, step_at=20, size=8.0, n=80):
    """Flat channel with one jump; noise ~0.02 so the step towers over it."""
    return [base + 0.01 * math.sin(i) + (size if i >= step_at else 0.0) for i in range(n)]


DAYS = 10                      # verify_days = 3 -> need a week-plus of record
N = DAYS * 144                 # 10-min cadence: 144 samples per day


def _peer_series(base=840.0, noise=0.5):
    """Steady peer channel: sample noise plus a realistic day-scale wander
    (the pack's sites drift a few tenths of a unit day to day)."""
    return [base + noise * math.sin(i / 9.0) + 0.05 * ((i * 13) % 7 - 3)
            + 0.5 * math.sin((i // 144) * 1.7) for i in range(N)]


def _pack(target_values, ch, other_values=None):
    target = station({ch: target_values}); target.station_id = "X"
    peers = []
    for n in range(3):
        p = station({ch: list(other_values[n]) if other_values else _peer_series()})
        p.station_id = f"P{n}"
        peers.append(p)
    return [target, *peers]


def test_step_detected_with_measured_size():
    # X's sensor jumps +8 for the last 5 days; peers hold steady
    v = _peer_series()[:N // 2] + [x + 8.0 for x in _peer_series()[N // 2:]]
    (f,) = step_flags(*_pack(v, "pressure_hpa"))
    assert (f.channel, f.action) == ("pressure_hpa", "correct")
    assert f.start == T0 + timedelta(days=5)
    assert "8.0" in f.note and "applied" in f.note
    assert f.end == T0 + timedelta(days=DAYS) - timedelta(minutes=10)


def test_network_wide_change_not_flagged():
    # the front moves every station together: residual stays flat
    peers = [_peer_series(base=810.0 + n) for n in range(3)]
    flags = step_flags(*_pack([x + 8.0 for x in _peer_series()], "pressure_hpa",
                              other_values=peers))
    assert flags == []


def test_one_off_weather_day_not_flagged():
    # one odd day (a front hitting the site) then back: the level never persists
    v = _peer_series()
    v[4 * 144:5 * 144] = [x + 9.0 for x in v[4 * 144:5 * 144]]
    assert step_flags(*_pack(v, "pressure_hpa")) == []


def test_gradual_ramp_not_flagged():
    # 0.1 C/day growth: every single-day change stays inside the noise band
    v = [7.0 + i * (0.1 / 144.0) + 0.05 * math.sin(i / 7.0) for i in range(N)]
    assert step_flags(*_pack(v, "temp_c")) == []


def test_step_into_flatline_not_double_reported():
    v = _peer_series(base=10.0)[: 4 * 144] + [6.5] * (N - 4 * 144)
    pack = _pack(v, "temp_c")
    flags = persist.run(pack)
    (f,) = [f for f in flags if f.issue == "flatline"]
    assert f.channel == "temp_c" and "6.5" in f.note
    assert [f for f in flags if f.issue == "step"] == []


def test_channels_without_plausible_offset_skipped():
    v = _peer_series(base=8.0)[: N // 2] + [x + 6.0 for x in _peer_series(base=8.0)[N // 2:]]
    assert step_flags(*_pack(v, "wind_kmh")) == []


def test_short_record_not_flagged():
    v = _peer_series()[: 3 * 144] + [x + 8.0 for x in _peer_series()[3 * 144: 5 * 144]]
    v += _peer_series()[5 * 144: 7 * 144]         # only 7 days: no room to verify
    assert step_flags(*_pack(v, "pressure_hpa")) == []
