Swapnaj Tolnure
swapnajtolnure123@gmail.com
Video: <paste the unlisted YouTube/Drive link here before submitting>
Run: python check.py <pack_dir>

# Plumbline

Checks a weather-station data pack and writes `flags.csv` into the folder you run it from.

## How to run

    python check.py path/to/pack          # writes ./flags.csv
    python check.py path/to/pack --report # also fills report/template.html into ./report.html

Python 3.11+, standard library only. Tests: `pip install pytest && pytest`.

## What each check does

Each row uses the exact `issue`, `action` and `channel` values you can filter in `flags.csv`. Thresholds live in `qc/rules.py`.

| `issue` | `action` | Channel | What it tests, in one line |
|---|---|---|---|
| `duplicate` | `correct` | `all` | A timestamp repeats: later copies are dropped and the first is kept. |
| `gap` | `keep` | `all` | More than 30 minutes between consecutive samples: flags the missing samples, not the good rows on either side. |
| `out_of_order` | `correct` | `all` | A timestamp moves backwards: the affected region is recorded and the rows are sorted. |
| `metadata_mismatch` | `keep` | `metadata` | Install latitude/longitude is more than 0.01° from the median of at least 10 valid GPS fixes; left unresolved for a site survey. |
| `out_of_range` | `exclude` | `rh_pct` | Relative humidity is above 100.05%: the whole saturation episode is excluded until a sustained 12-hour return below 100%. |
| `clock_offset` | `correct` | `all` | GPS time minus logger time is a near-whole hour (±60 s) over at least 100 fixes: correct by the measured offset, then drop duplicate stamps. |
| `flatline` | `exclude` | that channel | At least 18 identical consecutive samples: zeros in `ghi_wm2`/`rain_mm`, all of `wind_dir_deg`, and runs shared by at least half of the other stations are exempt. |
| `sentinel` | `correct` | that channel | One sample is outside its own 0.1–99.9 percentile band and more than 8 local MADs from both neighbours: corrected to missing. |
| `step` | `correct` | `temp_c`, `pressure_hpa` | A daily station-minus-network median changes by more than 4 MADs and holds for 3 days: corrected by the measured offset. |
| `scale_error` | `correct` | `wind_kmh` | The wind ratio to the network changes and stays constant across speed bins (spread ≤0.15, or ≤15% of the post ratio): corrected by the measured factor. |
| `dry_window` | `exclude` | `rain_mm` | Cumulative rain falls more than 5 mm behind the network median, keeps growing while the station is dry, and the deficit persists 3 days: the dry window is excluded; the real catch-up burst stays outside it. |
| `solar_bias` | `exclude` | `temp_c` | The station’s temperature-versus-GHI slope changes by at least 0.0015 °C per W/m² and the new slope persists for five 4-day windows: excluded from the diagnosed onset. |
| `common_mode` | `keep` | `temp_c`, `pressure_hpa` | A same-direction temperature or pressure anomaly appears at half the network or more on one day: emitted as a weather-context keep only on a station that already has its own fault. |

## What I did not get to

- **Tier 4 was cut:** there is no separate derived-dewpoint check (`rh_pct` versus `temp_c`) and no rain-in-sun check. On this pack every dewpoint-greater-than-temperature sample lies inside the `rh_pct` exclusion, so no separate row is missing here; an unseen pack could still contain a dewpoint-only fault.
- **Optional physics checks were not built:** pressure sanity against elevation and GHI-versus-noon are absent.
- **No GHI clock fallback:** the clock stage uses GPS RMC fixes only. If a pack has no usable NMEA, it emits no `clock_offset` row and does not fall back to solar-noon timing.
- **No generic change-point for channels beyond temperature and pressure:** the `step` detector covers those two; wind and rain have their own scale/divergence checks, and the other channels have none.

## Assumptions
_(timezone of the maintenance log, how offsets/ratios are estimated, anything ambiguous in the brief)_
