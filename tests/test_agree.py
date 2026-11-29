import math
from datetime import datetime, timedelta, timezone

from qc import agree, clock, evidence, working
from qc.load import GpsFix, Station
from qc.rules import RULES

UTC = timezone.utc
T0 = datetime(2025, 3, 1, 0, 0, tzinfo=UTC)
DAYS = 14                       # short records make MAD blind to a real plunge
STEP = 10
N = DAYS * 24 * (60 // STEP)                  # 1440 rows


def times():
    return [T0 + timedelta(minutes=i * STEP) for i in range(N)]


def peer_wind(i):
    """A neighbour's wind: diurnal cycle plus weather; calm nights included."""
    h = (i * STEP / 60) % 24
    return max(0.0, 8.0 + 6.0 * math.sin(2 * math.pi * (h - 14) / 24)
               + 2.0 * math.sin(i / 31.0) + 0.3 * math.sin(i * 2.399))


def second_channel(i, base=0.4):
    """A light drizzle that keeps falling for most of the record (a tip every
    10th row while it rains, ~2.9 mm/day), so the network has a live reference."""
    t = i / N
    return (0.4 if 0.25 < t < 0.85 else 0.0) * (1 if i % 10 == 0 else 0)


def st_pack(target_wind=None, target_rain=None, n_peers=3, peer_wind_f=peer_wind):
    """Four stations: build returns (target, peers, list-of-stations)."""
    ts = times()
    peers = []
    for p in range(n_peers):
        s = Station(station_id=f"P{p}", name="", lat=None, lon=None, elevation_m=None,
                    interval_min=STEP, channels=["wind_kmh", "rain_mm"],
                    times=list(ts), values={"wind_kmh": [peer_wind_f(i) for i in range(N)],
                                            "rain_mm": [second_channel(i) for i in range(N)]})
        peers.append(s)
    t = Station(station_id="X", name="", lat=None, lon=None, elevation_m=None,
                interval_min=STEP, channels=["wind_kmh", "rain_mm"],
                times=list(ts),
                values={"wind_kmh": list(target_wind) if target_wind else
                        [peer_wind_f(i) for i in range(N)],
                        "rain_mm": list(target_rain) if target_rain else
                        [second_channel(i) for i in range(N)]})
    return t, peers


WIND_RATIO = 0.25                            # a m/s-reading logger behind a km/h network
FAULT_DAY = 8                                # inside the clock-shifted period (shift at day 7)


def _wind_fault(i, day=FAULT_DAY):
    return peer_wind(i) * WIND_RATIO if i >= day * (N // DAYS) else peer_wind(i)


def test_wind_scale_detected_with_measured_factor():
    t, peers = st_pack(target_wind=[_wind_fault(i) for i in range(N)])
    flags = [f for f in agree.run([t, *peers]) if f.issue == "scale_error"]
    assert len(flags) == 1
    f = flags[0]
    assert (f.channel, f.action) == ("wind_kmh", "correct")
    assert f"{1 / WIND_RATIO:.2f}" in f.note or "4.0" in f.note      # measured pre/post
    assert "from sums" in f.note and "from medians" in f.note and "spread" in f.note
    assert "constant" in f.note or "flat across" in f.note
    assert "applied from" in f.note and "uncertain" in f.note
    # window starts at the fault, runs to the record end
    assert T0 + timedelta(days=FAULT_DAY - 1) <= f.start <= T0 + timedelta(days=FAULT_DAY + 1)
    assert f.end == T0 + timedelta(days=DAYS) - timedelta(minutes=STEP)


def test_wind_stall_not_corrected():
    # a stalled anemometer: under-reads more at high speed -> bins disagree
    def stall(i):
        base = peer_wind(i)
        s = base * (0.9 - 0.7 * min(base / 20.0, 1.0)) if i >= FAULT_DAY * (N // DAYS) else base
        return max(0.0, s)
    t, peers = st_pack(target_wind=[stall(i) for i in range(N)])
    flags = [f for f in agree.run([t, *peers]) if f.issue == "scale_error"]
    assert flags == [] or all("0.5" not in f.note for f in flags)
    # a pure stall with steep speed dependence must produce NO flag at all
    def stall2(i):
        base = peer_wind(i)
        return base * (1.0 - 0.85 * min(base / 12.0, 1.0)) if i >= FAULT_DAY * (N // DAYS) else base
    t2, p2 = st_pack(target_wind=[stall2(i) for i in range(N)])
    assert [f for f in agree.run([t2, *p2]) if f.issue == "scale_error"] == []


def test_healthy_wind_not_flagged():
    t, peers = st_pack()
    assert [f for f in agree.run([t, *peers]) if f.issue == "scale_error"] == []


def test_always_wrong_wind_not_flagged():
    # ratio 0.25 from day one: no change against the station's own earlier self
    t, peers = st_pack(target_wind=[peer_wind(i) * WIND_RATIO for i in range(N)])
    assert [f for f in agree.run([t, *peers]) if f.issue == "scale_error"] == []


# --------------------------------------------------------------------------- rain
def _dry_target():
    """Catches every tip until day 5, then the gauge blocks; network keeps raining;
    a blocked-gauge burst dumps the lot on cleaning day 9."""
    vals = []
    last = None
    for i in range(N):
        day = i / (N / DAYS)
        net = second_channel(i)
        if day < 5:
            vals.append(net)
        elif day < 9:
            vals.append(0.0)
        else:
            vals.append(net)
    # burst on cleaning day: 6 mm in one 10-min row
    idx = int(9.01 / DAYS * N)
    vals[idx] = 6.0
    return vals


def test_rain_blockage_flagged_with_last_wet_start_and_burst():
    t, peers = st_pack(target_rain=_dry_target())
    flags = [f for f in agree.run([t, *peers]) if f.issue == "dry_window"]
    assert len(flags) == 1
    f = flags[0]
    assert (f.channel, f.action) == ("rain_mm", "exclude")
    # starts at the last wet sample before the divergence, not the record start
    assert f.start > T0 + timedelta(days=3)
    # the catch-up burst is inside the exclusion, with the honest note
    assert f.end >= T0 + timedelta(days=9)
    assert "included in this exclusion" in f.note and "total is real" in f.note
    assert "timing is lost" in f.note


def test_natural_dry_spell_not_flagged():
    # the station misses a short 2 mm shower: three days, deficit inside the limit
    vals = [second_channel(i) for i in range(N)]
    a, b = int(5.2 / DAYS * N), int(6.1 / DAYS * N)
    for i in range(a, b):
        vals[i] = 0.0
    t, peers = st_pack(target_rain=vals)
    assert [f for f in agree.run([t, *peers]) if f.issue == "dry_window"] == []


def test_healthy_rain_not_flagged():
    t, peers = st_pack()
    assert [f for f in agree.run([t, *peers]) if f.issue == "dry_window"] == []


# --------------------------------------------------- clock shift does not change results
def _shifted_variant(shift=False):
    """Same pack, but in one variant the target's logger falls back 6 h at half
    the record (with GPS fixes proving it). The wind fault sits inside the
    shifted period, so without the corrected working copy the two variants would
    disagree."""
    t, peers = st_pack(target_wind=[_wind_fault(i) for i in range(N)])
    if shift:
        cut = t.times[N // 2]
        for i in range(N // 2, N):
            t.times[i] = t.times[i] - timedelta(hours=6)
        t.gps = [GpsFix(logger_time=t.times[i], kind="RMC",
                        gps_time=t.times[i] + timedelta(hours=6) if i >= N // 2 else t.times[i],
                        lat=40.0, lon=-105.0, alt_m=None, valid=True, checksum_ok=True)
                 for i in range(0, N, 6)]
    else:
        t.gps = [GpsFix(logger_time=t.times[i], kind="RMC", gps_time=t.times[i],
                        lat=40.0, lon=-105.0, alt_m=None, valid=True, checksum_ok=True)
                 for i in range(0, N, 6)]
    return t, peers


def test_shifted_clock_same_agreement_results():
    """The corrected working copy must erase the clock shift before agreement runs."""
    plain, p_plain = _shifted_variant(False)
    shifted, p_shift = _shifted_variant(True)
    f_plain = [f for f in agree.run(working.build([plain, *p_plain]))
               if f.issue == "scale_error"]
    f_shift = [f for f in agree.run(working.build([shifted, *p_shift]))
               if f.issue == "scale_error"]
    assert len(f_plain) == len(f_shift) == 1
    a, b = f_plain[0], f_shift[0]
    # windows are real UTC on both variants: the corrected stamps match
    factor_a = a.note.split("x")[-1].split()[0]
    factor_b = b.note.split("x")[-1].split()[0]
    assert factor_a == factor_b and float(factor_a) == 1 / WIND_RATIO
    assert a.start == b.start and a.end == b.end


# --------------------------------------------------------------- solar bias
SOLAR_DAYS = 40
SOLAR_N = SOLAR_DAYS * 144
SOLAR_FAULT_DAY = 20


def _solar_ghi(i):
    h = (i * 10 / 60) % 24
    return max(0.0, 1000.0 * math.sin(math.pi * (h - 6) / 12)) if 6 <= h <= 18 else 0.0


def _solar_station(sid, slope=0.002, offset=0.0, fault_slope=None, cold=False):
    vals = []
    for i in range(SOLAR_N):
        s = slope if (fault_slope is None or i < SOLAR_FAULT_DAY * 144) else fault_slope
        v = 10.0 + offset + s * _solar_ghi(i)
        if cold and 24 * 144 <= i < 27 * 144:
            v -= 8.0
        vals.append(v)
    ts = [T0 + timedelta(minutes=i * 10) for i in range(SOLAR_N)]
    return Station(station_id=sid, name="", lat=None, lon=None, elevation_m=None,
                   interval_min=10, channels=["temp_c", "ghi_wm2"], times=ts,
                   values={"temp_c": vals,
                           "ghi_wm2": [_solar_ghi(i) for i in range(SOLAR_N)]})


def _solar_pack(target, cold=False):
    peers = [_solar_station(f"P{n}", cold=cold) for n in range(3)]
    return [target, *peers]


def test_solar_bias_detected_from_own_slope_change():
    # a fixed +5 degC site offset is absorbed by the regression intercept
    target = _solar_station("X", offset=5.0, fault_slope=0.007)
    flags = [f for f in agree.run(_solar_pack(target)) if f.issue == "solar_bias"]
    assert len(flags) == 1
    f = flags[0]
    assert (f.channel, f.action) == ("temp_c", "exclude")
    assert "->" in f.note and "daytime" in f.note and "night" in f.note
    before, after = f.note.split("slope ")[1].split(" degC")[0].split(" -> ")
    before = float(before.replace("before ", ""))
    after = float(after.replace("after ", ""))
    assert after - before > 0.003
    assert T0 + timedelta(days=SOLAR_FAULT_DAY - 3) <= f.start <= T0 + timedelta(days=SOLAR_FAULT_DAY + 1)


def test_healthy_station_has_no_solar_bias():
    target = _solar_station("X", offset=5.0)
    assert [f for f in agree.run(_solar_pack(target)) if f.issue == "solar_bias"] == []


def test_network_cold_snap_is_not_solar_bias():
    # the whole network drops together: the station-minus-network residual does
    # not change slope, so this is weather, not a sunlight response
    target = _solar_station("X")
    assert [f for f in agree.run(_solar_pack(target, cold=True))
            if f.issue == "solar_bias"] == []


def test_solar_bias_action_comes_from_rules(monkeypatch):
    monkeypatch.setitem(RULES["agreement"], "solar_bias_action", "correct")
    target = _solar_station("X", fault_slope=0.007)
    (f,) = [f for f in agree.run(_solar_pack(target)) if f.issue == "solar_bias"]
    assert f.action == "correct"
    assert "circular" in f.note


# --------------------------------------------------------------- common mode
def _common_station(sid, flat=False):
    n = 14 * 144
    vals = [10.0 + 3.0 * math.sin(2 * math.pi * i / 144) for i in range(n)]
    if flat:
        for i in range(7 * 144, 9 * 144):
            vals[i] = 6.5
    else:
        for i in range(7 * 144, 9 * 144):
            vals[i] -= 10.0
    ts = [T0 + timedelta(minutes=i * 10) for i in range(n)]
    return Station(station_id=sid, name="", lat=None, lon=None, elevation_m=None,
                   interval_min=10, channels=["temp_c"], times=ts,
                   values={"temp_c": vals})


def test_common_mode_keeps_healthy_followers_but_not_a_flatlined_station():
    peers = [_common_station(f"P{n}") for n in range(3)]
    flat = _common_station("F", flat=True)
    known = [evidence.Flag(station_id="F", channel="temp_c",
                           start=T0 + timedelta(days=7), end=T0 + timedelta(days=9) - timedelta(minutes=10),
                           issue="flatline", action="exclude", note="stuck")]
    keeps = [f for f in agree.run([*peers, flat], known)
             if f.issue == "common_mode" and f.channel == "temp_c"]
    assert {f.station_id for f in keeps} == {"P0", "P1", "P2"}
    assert all(f.action == "keep" for f in keeps)
    # the non-follower keeps its own fault and gets no weather keep
    assert not [f for f in keeps if f.station_id == "F"]
    merged = evidence.merge(known + keeps)
    assert [f for f in merged if f.station_id == "F" and f.issue == "flatline"]


def test_common_mode_keeps_a_healthy_follower():
    peers = [_common_station(f"P{n}") for n in range(3)]
    keeps = [f for f in agree.run(peers)
             if f.issue == "common_mode" and f.channel == "temp_c"]
    assert len(keeps) == 3
    assert keeps[0].action == "keep" and "cold snap" in keeps[0].note
    assert T0 + timedelta(days=7) <= keeps[0].start < T0 + timedelta(days=9)
