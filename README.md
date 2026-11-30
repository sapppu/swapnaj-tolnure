Swapnaj Tolnure
swapnajtolnure123@gmail.com
Video: https://drive.google.com/file/d/1uJSl6HKks5qJoJAjwJREmzmPr9zUu7eU/view?usp=sharing
Run: python check.py <pack_dir>

# Plumbline

Plumbline reads a weather-station data pack, finds structural, physical and cross-station faults, and writes one row per finding to `flags.csv`. It also fills a two-page A4 report for a non-technical coordinator, using only the Python standard library.

## How to run

    python check.py path/to/pack          # writes ./flags.csv
    python check.py path/to/pack --report # also writes ./report.html

`flags.csv` is written into the directory you run the command from, not into the pack. Python 3.11+; the checker and report use the standard library only. Tests need pytest:

    pip install pytest
    pytest

The 86 unit and CLI tests build their own synthetic packs. The seven mutation tests in `tests/test_mutations.py` need the uncommitted `pack/` folder because they copy it and inject faults; without it they cannot run.

## What each check does

Fault thresholds are in `qc/rules.py`; fixed validity floors and unit conversions stay in the module that uses them (for example, the metadata check needs at least 10 valid GPS fixes). Detectors measure offsets, ratios and windows from the data; no station id, fault offset, step size or sentinel list is hardcoded. Every row uses the exact `issue`, `action` and `channel` strings below.

After clock, structure and physics, `qc/working.py` builds a corrected working copy: the measured clock offset is applied, rows are sorted, and later duplicate stamps are dropped. Persistence and agreement run on that copy. Every flag window is real UTC; a clock-shifted station's windows are corrected before they are written, and its duplicate and inversion counts are folded into the `clock_offset` note.

### Tier 1: structure, physics, persistence

| `issue` | Channel | Action | Test and measured number |
|---|---|---|---|
| `duplicate` | `all` | `correct` | A timestamp repeats. Later copies are dropped and the first is kept. The row covers the repeated stamps; the note counts extra copies and timestamps, and folds in any inversion at the block join. |
| `gap` | `all` | `keep` | More than 30 minutes between consecutive samples. The row covers the missing samples (first missing to last missing), not the good rows either side; the note gives the gap in minutes and the estimated number missing. |
| `out_of_order` | `all` | `correct` | A timestamp moves backwards and is not the join of a duplicate block. Adjacent inversions are merged into one region and the rows are sorted. A station with a clock offset gets no separate `out_of_order` row. |
| `metadata_mismatch` | `metadata` | `keep` | The larger of the install latitude and longitude differences from the median of at least 10 valid GPS fixes is more than 0.01°. The row is a keep for a site survey; the note gives both coordinates, the fix count and the measured separation. |
| `out_of_range` | `rh_pct` | `exclude` | Relative humidity is above 100.05%. One row covers the whole episode: a dip below the limit does not end it until 12 hours sustained below. The note counts samples and gives the peak. |
| `flatline` | that channel | `exclude` | At least 18 identical consecutive samples. Zeros in `ghi_wm2` and `rain_mm`, all of `wind_dir_deg`, and runs shared by at least half the other stations are exempt. A short nonzero rain run at the station's own smallest tip is also exempt when most peers are wet (resolution capping, at most 36 samples). The note gives the value and run length. |
| `step` | `temp_c`, `pressure_hpa` | `correct` | A station-minus-network daily median changes by more than 4 MADs of the day-to-day changes and holds for 3 days. The exact jump sample is localised; the correction is the measured median difference. The note gives the size. |

### Tier 2: clock and cross-station agreement

| `issue` | Channel | Action | Test and measured number |
|---|---|---|---|
| `clock_offset` | `all` | `correct` | GPS time minus logger time is a near-whole hour (±60 s) over at least 100 RMC fixes. The offset is normalised modulo 24 hours, applied to the affected rows, and duplicate stamps are dropped. The note gives the hours, fix count, duplicate count and inversion count; no separate `duplicate` or `out_of_order` row is emitted. |
| `scale_error` | `wind_kmh` | `correct` | The wind ratio to the neighbour mean changes by 4 MADs or a factor of at least 1.8 and holds for 3 days, and the post-change ratio is flat across speed bins (spread ≤0.15 or ≤15% of the post ratio). The correction factor is the ratio of sums on the stable sides; the median-of-per-row-ratios estimate is printed beside it with the spread between them. It applies only from the first sample where the ratio departs, and the note gives the break uncertainty. |
| `dry_window` | `rain_mm` | `exclude` | Cumulative rain falls more than 5 mm behind the network median, the deficit grows while the station is dry, and it persists 3 days. The dry window is excluded; a post-window burst of at least 5 mm is included in the exclusion, and the note says the total is real rain but its timing is lost. The note gives the deficit and dry sample count. |

### Tier 3: slope, sentinel, common mode

| `issue` | Channel | Action | Test and measured number |
|---|---|---|---|
| `sentinel` | that channel | `correct` | One sample is outside its own 0.1–99.9 percentile band and more than 8 local MADs from both neighbours. It is set to missing. The note gives the value, neighbours, local MAD and band. |
| `solar_bias` | `temp_c` | `exclude` | The station-minus-network temperature residual is regressed on GHI for daytime rows (above 20 W/m²). Four-day rolling slopes; the first ten windows are the station's baseline; five consecutive windows must move by at least 0.0015 °C per W/m² and the new slope must itself clear 0.0015. The note gives the slopes, onset range and day/night bias. |
| `common_mode` | `temp_c`, `pressure_hpa` | `keep` | Daily medians are compared with each station's own previous three days. When at least half the stations clear 1.5 MADs in the same direction, the strongest downward event is selected and every follower gets one keep at its largest excursion, healthy or faulted. A station that does not follow gets no keep, so its own fault row survives. The note gives the stations that moved and the excursion. |

Tier 4 was cut: there is no derived-dewpoint check (`rh_pct` versus `temp_c`) and no rain-in-sun check. On this pack every dewpoint-greater-than-temperature sample lies inside the S05 `rh_pct` exclusion, so no separate row is missing here; an unseen pack could still contain a dewpoint-only fault.

## What it found on the pack

The table summarises the 28 rows in `flags.csv` for the submitted pack. Windows and measured numbers are copied from that file; all dates are 2025 and times are UTC. The 14 `common_mode` rows are weather context, not sensor faults, and are listed separately.

| Station | Fault rows (issue, action, window UTC) | Measured evidence | Weather keeps (`common_mode`, keep) |
|---|---|---|---|
| S01 | none | No fault rows; clean control. | pressure 03-14 11:30, −22.5 hPa; temp 03-20 12:50, −14.3 °C |
| S02 | `step` correct, `pressure_hpa`, 03-21 17:20 → 04-11 23:50 | +6.51 hPa against the network; −6.51 hPa applied to later rows (raw station pressure, not sea-level reduced). | pressure 03-14 11:10, −19.5 hPa; temp 03-20 12:10, −13.2 °C |
| S03 | `flatline` exclude, `temp_c`, 03-18 06:00 → 03-21 14:00; `sentinel` correct ×4, `temp_c`, 03-05 14:20, 03-12 03:40, 04-02 22:10, 04-08 09:50 | 481 identical samples at 6.5 °C. Spikes −40, +85, −40, +85; local MADs 1.41, 3.56, 0.148, 0.222; band −6.8..26.2. | pressure 03-14 11:00, −21.4 hPa |
| S04 | `solar_bias` exclude, `temp_c`, 03-18 00:00 → 04-11 23:50; `dry_window` exclude, `rain_mm`, 03-23 06:00 → 04-02 16:30 | Slope −0.0000 → +0.0046 °C per W/m²; 5 rolling 4-day windows; onset 18–27 Mar; day-night +1.50 °C. Rain deficit 11.4 mm; 1501 dry samples; 33.4 mm burst at 16:10 included in the exclusion, total real, timing lost. | pressure 03-14 10:10, −18.7 hPa; temp 03-20 12:30, −15.3 °C |
| S05 | `out_of_range` exclude, `rh_pct`, 03-07 12:10 → 03-11 00:00; `metadata_mismatch` keep, `metadata`, 03-01 00:00 → 04-11 23:50 | 451 samples above 100.05%, peak 105%. Install 39.5700,−104.8957 versus GPS median 39.7540,−104.8957: 0.184° apart over 1146 valid fixes. | pressure 03-14 12:00, −19.0 hPa; temp 03-20 13:40, −16.2 °C |
| S06 | `clock_offset` correct, `all`, 03-24 16:10 → 04-11 23:50 | +6 h over 435 fixes; 36 duplicate timestamps (36 extra copies) and 1 inversion folded into this row; no separate structural rows. | pressure 03-14 12:10, −19.5 hPa; temp 03-20 12:30, −17.0 °C |
| S07 | `scale_error` correct, `wind_kmh`, 03-26 12:50 → 04-11 23:50 | Ratio of sums 0.95 → 0.26, ×3.63; median of per-row ratios 0.94 → 0.24, ×3.98 (spread 0.35); flat across 4 bins (spread 0.11). Applied from 12:50, break uncertain to 18:30. | pressure 03-14 10:40, −18.5 hPa; temp 03-20 11:40, −12.9 °C |
| S08 | `gap` keep, `all`, 03-16 14:00 → 03-18 01:30; `duplicate` correct, `all`, 04-05 00:00 → 23:50 | 2150 min gap, about 214 missing samples (last good 13:50, first good 01:40). 144 extra copies; 1 inversion at the join folded in. The 19×0.2 mm rain run is exempt as resolution capping. | pressure 03-14 11:00, −18.3 hPa |

The 14 `common_mode` keeps are the 14 March pressure low (all eight stations) and the 19–20 March cold snap (S01, S02, S04–S07). They are emitted for every follower, healthy or faulted; S03's temp is flatlined and S08's temp baseline crosses its gap, so neither follows the cold snap.

## Assumptions

- **Maintenance log timezone.** The log is in MDT, UTC−6. It is used only for corroboration after detection; the checker never reads `maintenance_log.md`. The S02 event at 17:20 UTC is 11:20 MDT and the S04 burst at 16:10 UTC is 10:10 MDT, which matches the log's "around 11 am" and "around 10". Deleting the log leaves `flags.csv` byte-identical.
- **S06 timeline.** Every row is in real UTC. The `clock_offset` row is in corrected time and says which logger stamp starts the shift; the duplicate and inversion counts are folded into that note, so there are no separate structural rows. Persistence and agreement see the corrected working copy, so their windows are corrected too.
- **Uncertain windows.** When the change point cannot be localised to one sample, the row starts at the first sample where the ratio departs and the note gives the uncertainty: the S04 solar onset is 18–27 March and the S07 wind break starts 12:50, fully arrived by 18:30 (the ramp itself is 15:10–15:40 inside it). The S02 step is localised to the exact sample 17:20. A gap row covers the missing samples; the note quotes the last good row before and the first good row after.
- **Brief choices.** `channel` is a data column, `all`, or `metadata`; cross-channel structure and clock issues use `all`, and the install-versus-GPS issue uses `metadata`. `keep` means "looks odd but is real"; `correct` means the data is recoverable; `exclude` means it is not. A clock shift is `correct` because the data is shifted, not lost. S05's metadata row is `keep`, not `correct`, because the GPS median repeats S04's install coordinate and cannot adjudicate itself. S04's 33.4 mm burst after the dry window is inside the exclusion and has no separate row: the total is real rain, and only the blocked period's timing is lost. Common-mode weather keeps are emitted for every follower, healthy or faulted. The data pack is not committed; `pack/` is ignored.

## Limitations and what I did not get to

- **Tier 4 was cut.** There is no derived-dewpoint check (`rh_pct` versus `temp_c`) and no rain-in-sun check. On this pack every dewpoint-greater-than-temperature sample is inside the S05 humidity exclusion, so no separate row is missing here; an unseen pack could still contain a dewpoint-only fault.
- **Optional physics checks were not built.** Pressure sanity against elevation and GHI-versus-noon are absent.
- **No GHI clock fallback.** The clock stage uses GPS RMC fixes only. If a pack has no usable NMEA, it emits no `clock_offset` row and does not fall back to solar-noon timing.
- **No generic change-point for channels beyond temperature and pressure.** The `step` detector covers those two; wind and rain have their own scale and divergence checks, and the other channels have none.
- **Common-mode keeps are evidence, not a weather log.** Every follower gets a keep, healthy or faulted. A station that does not follow gets no keep, so its own fault row survives; the keeps are still tied to the selected event.
- **S08's 19×0.2 mm rain run is exempt as resolution capping.** The value is S08's own smallest nonzero tip, the run is 19 samples (under the 36-sample cap), and every peer was wet in the window (peer sums 0.6–2.4 mm per 10 minutes; S08 totals 3.8 mm). A long run, a non-minimum value, or a dry network is still flagged, so a stuck gauge in dry weather is not hidden.
- **S07's row applies the ratio-of-sums factor 3.63.** It prints the median-of-ratios estimate 3.98 beside it (spread 0.35). The physical m/s→km/h conversion is 3.6, and the estimator range on these rows is 3.5–4.0. If the hardware documentation fixes the unit conversion, 3.6 should win over the continuity fit.
- **S05's metadata row is a keep.** The GPS latitude repeats S04's install coordinate to 0.0001°, so the GPS cannot say which coordinate is wrong. A site survey or a second receiver is required.
- **S04's solar slope has no lapse correction.** It is measured on raw `temp_c` minus the masked network median: −0.0000 → +0.0046 °C per W/m². A lapse-corrected split gave +0.0040; the difference is the estimator, not the fault.
- **S02's correction is −6.51 hPa on the raw pressure column.** The sea-level-reduced step is +8.28 hPa; applying that to raw pressure would over-correct by about 1.8 hPa.
- **S04's rain window starts at 03-23 06:00**, one row after the genuine 05:50 tip, so it contains 1501 dry samples rather than 1502. It extends through the 33.4 mm burst to 04-02 16:30; the total is real, only the timing is lost.
- **Thresholds.** `metadata_max_offset_deg = 0.01` was added: healthy sites agree with GPS to 0.0001° or better, the suspect site differs by 0.184°, and 0.01° is loose enough for a survey offset but still catches a 20 km error. `wind_scale_factor = 1.8` and `wind_bin_rel_tolerance = 0.15` were added during mutation testing. The rain resolution cap adds `flatline_resolution_max_run = 36`, a general 6-hour cap. No other threshold in `qc/rules.py` was changed. The step detector's design changed after naive 3-hour block medians fired 16 false positives on healthy stations: it now uses daily residual medians, a mean reference, and a reference-leak filter. Those are algorithm changes, not new numeric limits.
- **Mutation caveat.** Injecting a pressure step or a wind scale changes the network reference, so an existing peer correction can shift slightly. The mutation tests assert the injected station and that originally healthy stations stay free of real faults; they do not require pre-existing corrections on already-faulty peers to be invariant.
- **Test scope.** The seven mutation tests read `pack/`, which is not committed. The other 82 tests use synthetic packs and run anywhere.
- **Least certain calls.** The S07 wind factor (3.63 from sums versus 3.98 from medians and the physical 3.6), the S05 metadata keep, the S08 resolution-cap exemption, and the S04 solar onset range are the decisions I would revisit first.

## Repo layout

```
.
├── .gitignore               keeps pack/, caches and archives out of git
├── check.py                 CLI: load pack, run stages, write flags.csv, optional report
├── qc/
│   ├── load.py              pack reader, Station model, NMEA parser
│   ├── evidence.py          Flag model, merge, flags.csv writer
│   ├── rules.py             fault thresholds
│   ├── structure.py         duplicate, gap, out_of_order, metadata_mismatch
│   ├── physics.py           out_of_range (RH)
│   ├── clock.py             clock_offset
│   ├── working.py           corrected working copy
│   ├── change.py            shared change-point helpers
│   ├── persist.py           flatline, step, sentinel
│   ├── agree.py             scale_error, dry_window, solar_bias, common_mode
│   └── report.py            fills report/template.html
├── report/
│   └── template.html        report layout
├── report.html              generated two-page A4 report for this pack
├── flags.csv                generated 28 rows for this pack
├── tests/                   unit, CLI and mutation tests
├── notes/                   brief, plan, recon findings
├── ai_logs/                 chat export and recon probe scripts
├── DECISIONS.md             five brief questions, in the candidate's own words
└── README.md
```
