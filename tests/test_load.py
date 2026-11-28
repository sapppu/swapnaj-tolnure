from datetime import timezone

from qc import load


def test_loads_stations_and_discovers_channels(tiny_pack):
    stations = load.load_pack(tiny_pack)
    assert [s.station_id for s in stations] == ["A1", "B2"]
    st = stations[0]
    assert "temp_c" in st.channels and "ghi_wm2" in st.channels
    assert len(st.times) == 6 and st.times[0].tzinfo == timezone.utc
    assert st.values["pressure_hpa"][0] == 840.0


def test_gps_parsed_and_bad_line_skipped(tiny_pack):
    st = load.load_pack(tiny_pack)[0]
    assert len(st.gps) == 1
    fix = st.gps[0]
    assert fix.checksum_ok and fix.valid
    assert abs(fix.lat - 40.0) < 1e-6 and abs(fix.lon + 105.0) < 1e-6
    assert fix.gps_time.isoformat().startswith("2025-03-01T00:00:00")


def test_missing_gps_and_log_are_fine(tiny_pack):
    for p in (tiny_pack / "gps").glob("*"):
        p.unlink()
    (tiny_pack / "maintenance_log.md").unlink()
    assert len(load.load_pack(tiny_pack)) == 2


def test_bad_row_skipped_not_fatal(tiny_pack):
    f = tiny_pack / "data" / "A1.csv"
    f.write_text(f.read_text() + "not-a-time,1,2,3,4,5,6,7\n")
    st = load.load_pack(tiny_pack)[0]
    assert st.skipped_rows == 1 and len(st.times) == 6
