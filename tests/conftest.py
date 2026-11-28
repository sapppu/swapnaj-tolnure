import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def nmea(body: str) -> str:
    c = 0
    for ch in body:
        c ^= ord(ch)
    return f"${body}*{c:02X}"


@pytest.fixture
def tiny_pack(tmp_path):
    """A minimal valid pack: two stations, six rows each, one GPS file, a log."""
    pack = tmp_path / "pack"
    (pack / "data").mkdir(parents=True)
    (pack / "gps").mkdir()
    (pack / "stations.csv").write_text(
        "station_id,name,lat,lon,elevation_m,installed,logger_interval_min\n"
        "A1,Alpha,40.0,-105.0,1500,2023-01-01,10\n"
        "B2,Beta,40.1,-105.1,1600,2023-01-01,10\n"
    )
    header = "timestamp_utc,temp_c,rh_pct,pressure_hpa,wind_kmh,wind_dir_deg,rain_mm,ghi_wm2\n"
    rows = "".join(f"2025-03-01 00:{m:02d},2.0,50.0,840.0,5.0,90,0.0,0\n" for m in range(0, 60, 10))
    for sid in ("A1", "B2"):
        (pack / "data" / f"{sid}.csv").write_text(header + rows)
    rmc = nmea("GPRMC,000000.00,A,4000.0000,N,10500.0000,W,0.0,0.0,010325,,,A")
    (pack / "gps" / "A1.nmea").write_text(f"2025-03-01 00:00:01,{rmc}\n2025-03-01 00:10:00,$GPRMC,garbage\n")
    (pack / "maintenance_log.md").write_text("# log\n")
    return pack
