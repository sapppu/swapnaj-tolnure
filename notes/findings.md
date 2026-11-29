# Recon findings

Filled 2026-11-28 from the raw rows in `pack/data/*.csv`, `pack/gps/*.nmea` and `pack/stations.csv`.
Method: the probe scripts in `ai_logs/recon/` (recon.py overview, dig1–12 targeted digs, gps.py
NMEA cross-check, verify.py, final.py), plus follow-up one-off probes recorded below. Recon numbers
were computed from the raw rows; build-note and ledger numbers were computed from the corrected
working copy the code actually flags. Where the two differ, the emitted code number is authoritative
and the raw check is cited beside it; nothing is copied from the build plan.

## Hypotheses (10 rows)

| Station | Hypothesis (prior) | Test | Verdict | Evidence |
|---|---|---|---|---|
| S01 | healthy control; noisiest pressure | channels inside network envelope after allowing own sd | **confirmed** | All 7 channels track the network daily curve. Sea-level-pressure median bias vs network is only +1.54 hPa but IQR 4.95 hPa — the widest scatter of the 8 (next widest: S02 7.70 is the faulted one; healthy others 0.83–1.79). Its scatter is noise, not drift: daily bias stays in ±2 hPa of its own mean all period (04-10 +1033 vs baseline ~1018 is a 2-day storm, network-wide). GPS: 4 bad NMEA checksums of 1174 lines, 14 no-fix lines, position matches stations.csv to 0.0001°. |
| S02 | pressure step near 03-21 17:20 | station minus other seven, raw pressure column and sea-level-reduced check | **confirmed** (size measured; two conventions) | Raw station-pressure residual vs 7-station mean: pre median **+17.76 hPa**, post median **+24.31 hPa**, step **+6.56 hPa**; the single sample jump at **2025-03-21 17:20** is 17:10 18.19 → 17:20 24.76 = **+6.57 hPa**. The code's masked-peer median estimator gives **+6.51 hPa**, so the row corrects the raw `pressure_hpa` column by −6.51. Sea-level reduction scales the same jump to **+8.28 hPa** (recon's −0.52 → +7.76), which is not the column being corrected. Plan's +7.94 is close to the reduced value. Matches maintenance note 03-21 (board swap ~11:00 local = 17:20 UTC, uncalibrated spare). |
| S03 | temp frozen; isolated spikes | longest run of identical values; isolated outliers | **confirmed** | `temp_c` frozen at **6.5 °C for 481 consecutive samples, 2025-03-18 06:00 → 2025-03-21 14:00** (value 6.5 occurs 482× total; one extra outside the run). Four isolated spikes, each 1 sample between two normal neighbours: **−40.0 at 03-05 14:20, +85.0 at 03-12 03:40, −40.0 at 04-02 22:10, +85.0 at 04-08 09:50** — classic sensor sentinels, not weather. The raw rows put the spike on the sample whose value is −40/85; the earlier recon times were the start of the preceding 10-minute interval and are corrected here. |
| S04 | rain tracks network then stops; later burst | cumulative rain vs network median; every nonzero row | **confirmed** (window edges measured) | Before 03-23 S04 tracks the network (03-15..04-02 totals: S04 5.2 mm vs peers 31.0–45.0). Last natural rain **03-23 05:50 (0.2 mm)**, so the exclusion starts on the next row, **03-23 06:00**; window **03-23 06:00 → 04-02 16:30**, **1501** dry samples plus the 3-sample burst. Network median daily rain 03-29→04-01 ≈ **32.6 mm** while S04 records **0.0**. Then a burst of **33.4 mm in 20 min (11.0 + 11.2 + 11.2), 04-02 16:10–16:30, with GHI 644–662 W/m² and RH 28–32 %**. The burst is now **included in the exclusion**: its total is real rain (the blocked funnel had stored it), but its timing is lost, so the row says exactly that. Matches note 04-02 (funnel full of leaves, cleaned ~10:00 local = 16:10 UTC). |
| S04 | temperature bias grows with sunlight after 15 Mar | residual vs GHI, before/after | **confirmed** (slope, not offset) | Code uses the raw `temp_c` minus the median of the other stations, with samples already excluded/corrected masked, regressed on GHI (>20 W/m² rows only): before **−0.0000 °C per W/m²**, after **+0.0046 °C per W/m²**; daytime median residual +1.20 °C vs night −0.30 °C after onset. The rolling 4-day slopes first hold for 5 windows at 27 Mar and walk back to an onset range of **18–27 Mar**. Recon's lapse-corrected (0.0065 °C/m) split at 15 Mar gave +0.0040; that is the same physical signal under a different estimator/correction, not a different fault. A constant-offset rule would fire late and correct by the wrong amount — the fault is a slope. Plausible cause: white paint note 03-15 (screen moved/reflectance changed). |
| S05 | RH above 100; metadata vs GPS mismatch | max RH per day; stations.csv vs GPS | **confirmed** (window intermittent at the start) | **451 samples with rh_pct > 100, peak 105 %, first 2025-03-07 12:10, last 2025-03-11 00:00.** Not strictly contiguous: 03-07 afternoon–03-08 midday dips under 100 between bursts; **sustained above 100 from 03-08 13:10**; after 03-11 never again (except 1 sample at 00:00). An "exclude until it returns under 100" rule would end the window on 03-07 — the flag must cover the full episode. Metadata: stations.csv install lat **39.57** vs GPS median lat **39.75395** (**0.184°** ≈ 20 km off); the GPS latitude itself is S04's install latitude to 0.0001°, so the fix is the suspect source, not proof that the install coordinate is wrong. The checker emits one row: `S05,metadata,2025-03-01 00:00,2025-04-11 23:50,metadata_mismatch,keep`, note “install 39.5700,−104.8957 vs GPS median 39.7540,−104.8957 over 1146 valid fixes: 0.184 deg apart; coordinate source unresolved, needs a site survey or a second receiver”. A site survey (or a second receiver at the site) would settle which coordinate is right; do not correct it from the duplicated GPS. Also 76 samples where derived dewpoint > temp. |
| S06 | clock reverts to local time at reboot | GHI timing over time; GPS vs logger | **confirmed** | GPS-minus-logger offset is 0 s (±2 s) until **2025-03-24 11:00**, then alternates +21600 s (day) / −64800 s (night) — the logger switched to **local time (UTC−6)**. First timestamp decrease in the CSV: **03-24 16:00 → 10:10**, creating **36 duplicate timestamps (10:10 → 16:00)** with different values (double-write of the same hour). Before the reboot GHI peaks 19:10–19:40 UTC like peers; from 03-25 peaks land **12:10–13:30** = 6 h early. Deep-night GHI (solar zenith >100°) reaches **962 W/m²** at S06 vs **max 2.0 W/m²** at every other station — the daylight curve is sitting in the night window. Last row **04-11 17:50** vs peers 23:50: still 6 h short, the logger never went back to UTC. Correction: +6 h on all rows from 03-24 16:00, then dedupe 36. The 36 duplicates and the one inversion are **folded into the clock row**, which carries the counts; no separate `duplicate` or `out_of_order` row is emitted. |
| S07 | wind scale changes and stays constant | ratio to neighbours, binned by speed | **confirmed** (break time measured) | The emitted row now gives two estimates on the stable sides: **ratio of sums 0.95 → 0.26**, factor **0.95/0.26 = 3.63**, and **median of per-row ratios 0.938 → 0.236**, factor **3.98**; the gap between the two factors is **0.35**. The row applies the ratio-of-sums factor **×3.63 from 03-26 12:50 onward** (the earliest sample where the ratio departs) and records the break uncertainty as **12:50–18:30**. Flat across 4 speed bins (spread 0.11). Alternative estimators on the same rows: pre/post slope-through-origin **3.50**, all-post slope through origin 1/0.2695 = **3.71**, physical m/s→km/h **3.6**. So the defensible range is **3.5–4.0**; 3.63 is the ratio-of-sums estimate used in the row. The ramp itself is **15:10–15:40** (15:10 ratio 0.549, 15:40 0.062, settled ≈0.04–0.09 within the hour); the wider row window is the honest range because a two-sided fit cannot separate adjacent splits inside it. Constancy across post-break neighbour-speed bins: 0–4 km/h 0.289 (n=277), 5–9 0.222 (n=1338), 10–14 0.206 (n=594), 15–19 0.351 (n=85), 20–24 0.376 (n=10). Matches note 03-26 (new anemometer, different brand). |
| S08 | gap; one day duplicated | interval histogram; duplicate rows | **confirmed** (position of the copy measured) | **Gap 2025-03-16 13:50 → 2025-03-18 01:40 (2 150 min, 214 missing samples)** — matches note 03-17 (SIM topped up "in the evening" 03-17 local = 01:40 UTC 03-18). **144 duplicate timestamps, all of 04-05 00:00 → 23:50, each twice, values identical** (e.g. 04-05 00:00 both rows temp 2.9 / GHI 119). Position modified: the copy is **appended at the end of the file, after the 04-11 23:50 row** — 6 days out of order at the tail, not interleaved. The single inversion at the join is **folded into the duplicate row**, not emitted separately. |

## Beyond the table (needed by the detectors)

- **Common-mode events (real weather, not sensor faults):** 14 Mar sea-level pressure drops **−22 to −27 hPa vs every station's own baseline at all 8 stations the same day**; 19 Mar all stations sit +1.8 to +6.2 hPa above baseline. Any cross-station check must compare each station to its own baseline and look for change, never level — S01's ±5 hPa scatter would otherwise flag constantly. The detector now emits a `keep` row **for every station that follows the event, healthy or faulted**: on this pack that is **8 pressure keeps** (S01–S08) and **6 temp keeps** (S01, S02, S04, S05, S06, S07). S01 is the clean control and now gets two rows; S03's temp is flatlined and S08's temp baseline straddles its gap, so neither follows the cold snap and neither gets a temp keep.
- **Shared flatline:** `ghi_wm2` identical for 67 samples ending 2025-03-01 12:30 at **all eight stations** — an overcast/icy morning, common mode, not a fault. Any flatline detector must exempt network-wide runs.
- **S05/RH=100 samples:** rh == 100 occurs at every station (1–43 samples); only S05 exceeds 100. Threshold must be strictly above 100 (plan's 100.05 works).
- **Dewpoint > temp** occurs only at S05 (76 samples, all inside the RH>100 episode) — same fault, report once, on `rh_pct`.
- **S06 has 2 604 night-window samples vs ~2 585 peers** and no missing data: nothing is lost, it is shifted, so action is `correct`, not `exclude`. Its flag windows are reported in **corrected UTC**.
- **S08's file ends at the duplicated 04-05 block**: peers end 04-11 23:50; S08's real data also ends 04-11 23:50 but the last 144 rows of the file are the out-of-order copy.
- **S05 metadata**: install coordinate 39.57,−104.8957; the 1 146 valid GPS fixes have median 39.75395,−104.8957, a **0.184°** latitude offset. The GPS latitude is S04's install latitude to 0.0001°, so the coordinate is internally duplicated and cannot adjudicate itself. The row is `keep`; only a site survey or a second receiver at the site can say which coordinate is wrong.

## Maintenance notes (12): matched to a finding or dismissed

Log is in local time (MDT, UTC−6) — the S02 and S04 event times in UTC both land where the log's
"around 11 am" / "around 10" predicts (17:20 UTC = 11:20 MDT; 16:10 UTC = 10:10 MDT), which is the
independent confirmation of the −6 offset. It is corroboration only; no detector reads it.

| # | Note (date, station) | Verdict |
|---|---|---|
| 1 | 03-02 S01 cleared snow off solar panel | **dismissed** — no fault in S01 data before or after |
| 2 | 03-06 S03 routine check, spider webs brushed off | **dismissed** — routine visit, nothing to match |
| 3 | 03-10 S05 "humidity says 100 all week" | **matches S05 RH>100** — window 03-07 12:10 → 03-11 00:00 UTC, 451 samples, peak 105 % |
| 4 | 03-15 S04 fence/post repainted white | **matches S04 temp slope** — daylight-correlated bias starts after 15 Mar (code slope −0.0000 → +0.0046 °C per W/m², onset 18–27 Mar; recon's lapse-corrected split gave +0.0040) |
| 5 | 03-17 S08 SIM topped up, data "came back in the evening" | **matches S08 gap** — 03-16 13:50 → 03-18 01:40 UTC; evening 03-17 MDT = 01:40 UTC 03-18 |
| 6 | 03-21 S02 pressure board swapped ~11 am, not calibrated | **matches S02 step** — raw station-pressure step **+6.51 hPa** at 03-21 17:20 UTC = 11:20 MDT (sea-level-reduced **+8.28**); uncalibrated spare explains the offset |
| 7 | 03-24 S06 battery swapped, "clock showed the right time on the screen so I left it" | **matches S06 clock revert** — logger went to local time at 03-24 16:00 UTC; the "right time" on screen was local |
| 8 | 03-26 S07 new anemometer fitted, different brand | **matches S07 wind scale** — ratio of sums 0.95 → 0.26 at 03-26 ~15:10–15:40 UTC; ratio-of-sums factor **×3.63** (median-of-ratios ×3.98; range 3.5–4.0) fits the different brand |
| 9 | 03-31 S01 snowed in, data still coming | **dismissed** — no gap at S01, data continuous |
| 10 | 04-02 S04 rain funnel cleaned ~10, was full of leaves/bird nest | **matches S04 rain burst** — 33.4 mm in 20 min starting 04-02 16:10 UTC = 10:10 MDT, in full sun |
| 11 | 04-05 S08 "website showed the same day twice? probably the website" | **matches S08 duplicate** — the duplicate day is in the logger CSV itself, appended after 04-11; not a website artefact |
| 12 | 04-09 S03 routine check, all good | **dismissed** — routine visit, nothing to match |

All 12 are accounted for: 8 match a finding and 4 are dismissed; none is left dangling.

## Where the plan was wrong (for DECISIONS.md Q3, and to keep the data honest)

1. **S02 step size:** plan says +7.94 hPa; the raw station-pressure median-to-median step is **+6.51 hPa** in the code's masked-peer estimator (**+6.56** with all peers; instantaneous **+6.57**). Sea-level reduction gives **+8.28 hPa**, which is where the plan's magnitude came from. Direction and timing are right; the code corrects the raw column by −6.51.
2. **S07 post-break ratio:** plan says "constant 0.24–0.29 in every well-populated bin"; measured binned medians 0.206–0.289 for n≥594 bins (0.351/0.376 in thin high-speed bins, n=85/10). The constancy test holds but the band is wider than claimed.
3. **S05 window contiguity:** plan presents 451 samples as one clean window; 03-07 12:10 → 03-08 12:50 is intermittent (dips under 100 between bursts). A naive "exclude until it returns under 100" rule would truncate the episode on day one.
4. **A dead-end tool, kept as evidence:** dig5.py's first night-GHI pass used solar geometry without longitude and "showed" night-time GHI at every station. Corrected (solar hour angle needs longitude) the result is the opposite and clean: deep-night GHI ≤ 2.0 W/m² everywhere except S06's shifted curve at 962 W/m².

## Detector implications (short)

- Thresholds live in `qc/rules.py`; nothing here gets hardcoded per station anywhere else.
- Flatline: exempt zeros in `ghi_wm2`/`rain_mm`, allow capped runs in `wind_dir_deg`, and exempt runs shared by most stations (03-01 morning).
- Step/change-point: rolling-median change > 4×MAD persisting ≥3 h, vs the station's own prior baseline.
- Wind: ratio vs neighbour mean binned by speed; require flat across well-populated bins; correct by measured pre/post ratio.
- Clock: GPS−logger offset ≈ whole hours over 100+ samples → correct + dedupe, with duplicate/inversion counts folded into the clock row. No GHI solar-noon fallback is implemented: if the NMEA is unusable, no clock row is emitted.
- RH: window covers the whole episode including intermittent edges (03-07 → 03-11).
- Rain: cumulative station vs cumulative network median, growing divergence > 5 mm.

## Detector build notes (tier 1, for the tuning pass)

- **Flatline**: `min_run=18`, zeros exempt in ghi/rain, `wind_dir_deg` exempt (resting vane), and a run shared by >= half the network is suppressed (the 03-01 morning zero-GHI run - exempted as zeros anyway). A flatline inside a window physics already excluded (S05's 21-sample 104 %-run) is dropped: one fault, one row. `persist.run` receives earlier stages' flags via `check.py`.
- **Step** (the hard one): raw-series block medians fire on the diurnal cycle (~16 degC evening-to-morning); station-minus-network residuals still carry day-scale site wander (S02 resid IQR 7.7 hPa), so 3 h-seven-block verification fired 16 false positives on healthy stations. Final design: change-point on **daily resid medians** (median of other stations' values, leave-one-out), boundary must clear 4xMAD of day-to-day changes AND persist 3 days; localization finds the exact jump sample inside the boundary day-pair; a boundary landing inside a same-channel flatline window is skipped (S03's freeze is one flag, not two). Reference is the **mean**, not median, of others: with raw pressures spread 60 hPa, S02's +6.5 hPa raw step flips which site carries the median and drags everyone's resid by ~7 hPa; against a mean a single step moves peers by only step/(n-1). A `reference-leak` filter then drops events that cluster at one instant across stations unless one station moved ~(n-1)x larger and opposite-signed (the real fault).
- **S08 rain run**: the 19 identical 0.2 mm samples (03-29 23:10–03-30 02:10) are **no longer flagged**. The general resolution-cap exemption drops a nonzero rain run only when (a) the value is the station's own smallest nonzero tip, (b) the run is at most `flatline_resolution_max_run = 36` samples, and (c) at least half the peers recorded rain in the same window. The raw network was wet throughout (peer sums 0.6–2.4 mm per 10 min; 2–6 peers wet at every sample; S08 totals 3.8 mm), so this is light rain at the gauge's resolution, not a stuck gauge. A long run, a non-minimum value, or a dry network is still flagged.
- **Step size convention**: flags.csv now says **+6.51 hPa** and names it “raw station pressure, not sea-level reduced”. That is the code's masked-peer median-to-median level change; all-peer median-to-median is +6.56 and the instantaneous jump +6.57. Recon's +8.28 is the same jump after sea-level reduction, not a different measurement. The row's `correct` action subtracts the raw +6.51.

## Tier 2 build notes (wind scale + rain divergence, and the corrected working copy)

- **Working copy**: after clock/structure/physics, `qc/working.py` builds each station's corrected copy (clock offset applied from `clock.shifts`, stamps sorted, later duplicate stamps dropped); persist/agree run on it. `Station.orig(i)` is **corrected UTC**, so every flag window is real UTC. A shifted-clock station now produces the same agreement results and the same windows as a correct-clock one (tested).
- **Wind**: change-point on the daily **ratio of summed** station wind to summed network wind (per-row ratio medians wander too much with each day's wind distribution); broken ratio must persist 3 days; then a robust two-sided split fit inside the boundary-day pair localises the break, reporting a tight window or an honest range. The emitted factor is now the **ratio of sums** on the stable sides: 0.95 → 0.26, **×3.63**; the median-of-per-row-ratios estimate is printed beside it (0.94 → 0.24, ×3.98), with the **0.35 spread** between the two factors. The correction applies only from the localised break (row start 03-26 12:50, the first sample where the ratio departs; uncertainty to 18:30). Constancy across speed bins decides scale vs stall: bin spread <= 0.15, or <=15% of the post ratio, allows a unit error (measured spread 0.11 on the pack; the 2.5x mutation's larger post ratio needed the relative form), a stalled gauge's speed-dependent ratio does not pass. A multiplicative boundary test (`wind_scale_factor`) backs up the additive MAD test for large factors. Recon's ramp 15:10–15:40 sits inside the window. Estimator range 3.5–4.0 (see Limitations).
- **Rain**: cumulative station-vs-network-median error change-pointed on daily medians. Healthy sites naturally sit tens of mm off the network (S01 +30.6 over the period), so absolute thresholds are out; the deficit must (a) persist 3 days, (b) move while the station recorded no rain, and (c) end beyond the 5 mm limit. Window starts on the row **after** the last wet sample before the divergence (**03-23 06:00**, not the 05:50 tip), and **extends through the catch-up burst** to its last wet sample (**04-02 16:30**); 1501 samples are dry and the 3 burst samples are inside the exclusion. The note says the burst total is real rain but its timing is lost.
- **Reference-leak filter**: shared now (`change.drop_reference_leak`): one event landing on several stations at once is dropped unless one moved ~(n-1)x larger and opposite-signed - the real fault vs the echo its step leaves on everyone else's reference.

## Tier 3 build notes (solar slope, isolated sentinels, common mode)

- **Solar slope**: the response is `temp_c` minus the median of the other stations at the same corrected timestamp, regressed on `ghi_wm2` for daytime rows only. A fixed site offset is absorbed by the intercept, so no lapse correction is needed. Four-day rolling slopes; the first ten windows define the station's own baseline; five consecutive windows must move by `temp_ghi_slope_min` and the new slope itself must clear `solar_min_new_slope`. On the pack S04 goes from **-0.0000 to +0.0046 degC per W/m2**, first sustained window 27 Mar, with a backward half-threshold ramp putting the onset range at **18-27 Mar**; the post-onset daytime median residual is +1.20 degC vs -0.30 at night. S01 and S05 do not pass the new-slope guard (their post-change slopes drift back through zero), so they stay clean. The action is `exclude` by default; the rules comment records why a GHI-based "correct" is circular.
- **Sentinels**: each sample is tested against its own station's 0.1-99.9 percentile band, then must sit more than `sentinel_mad_multiple` local MADs from **both** neighbours. A zero local MAD is left to the flatline check. `wind_dir_deg` is unwrapped around the local circular mean, so a 0/360 wrap is not a jump but a 180-degree spike still is. On the pack this reports exactly four rows for S03: **03-05 14:20 -40, 03-12 03:40 +85, 04-02 22:10 -40, 04-08 09:50 +85**. These are the sample stamps; the recon probe's interval-start times are ten minutes earlier. No healthy channel produces a sentinel.
- **Common mode**: daily medians per station against their own prior three days; a channel fires when at least half the available stations clear 1.5 MADs in the same direction. The selected event per channel is the strongest downward one (a cold snap or pressure low is what mimics a stuck-low sensor), and **every follower** gets one `keep` row at its largest physical excursion, healthy or faulted. A station that does not follow (flatlined, masked, or outside the excursion) gets no keep, so its own fault flag survives. On the pack: **14 Mar pressure low** (8 keeps, S01–S08) and **19-20 Mar cold snap** (6 temp keeps: S01, S02, S04, S05, S06, S07; S03 is flatlined and S08's baseline straddles its data gap, so neither follows). **S01, the clean control, now gets two rows**: pressure −22.5 hPa at 03-14 11:30 and temp −14.3 °C at 03-20 12:50. S04's temp keep survives beside its solar-bias row: the keep says the cold snap was weather, the solar row says the daylight slope is still a separate fault.
- **Verification**: `python check.py pack` gives **28 flags**. The tier-3 rows are S04 `solar_bias`, S03's four `sentinel` rows, and the two common-mode keep sets; the other rows are the structure/physics/persist/tier-2 faults plus the S05 metadata keep. **S01 now has two common-mode rows** (pressure and temp). Full suite: **89 passed** (82 original + 7 mutation tests).

## Mutation tests

`tests/mutate_pack.py` builds copies and returns a metadata dict for each injected fault;
`tests/test_mutations.py` runs the unmodified `check.py` in a clean folder.  Station
indices are selected from the baseline flags at run time, never written as Sxx ids.

- **shift_step** — +12 hPa pressure added to S03 from 03-30 09:30.  Found as `step`,
  start 03-30 09:30, measured **+11.73 hPa** (the leave-one-out network median differs
  slightly from the injected constant); S01 stayed clean.
- **plant_flatline** — S08 `temp_c` held at 3.1 for 36 samples from 03-31 13:00.  Found
  as `flatline`, exactly 36 samples, 03-31 13:00–18:50.
- **duplicate_day** — S02 03-22 appended again (144 rows).  Found as `duplicate` with
  144 extra copies; the append also creates one `out_of_order` inversion at the join,
  which is folded into the duplicate note rather than emitted as a second row.
- **scale_channel** — S02 `wind_kmh` multiplied by 2.5 from 03-30 09:30.  The first run
  missed it: the additive 4-MAD test saw a 1.4 ratio change against 0.41 daily-change
  MAD, just under 4σ.  Fixed generally with a multiplicative boundary test
  (`factor_boundaries`, `wind_scale_factor=1.8`) plus a relative speed-bin constancy
  check (`wind_bin_rel_tolerance=0.15`), because a large factor scales the bin scatter
  too.  Found as `scale_error`, start 03-30 08:30, ratio **0.79 → 2.40** (correction
  x0.33), and S07’s original factor was unchanged in the base run.
- **shift_clock** — S02 stamps moved 3 h earlier from 03-30 09:30; its GPS first column
  moved with the logger while the RMC sentence kept true time.  Found as `clock_offset`,
  start 03-30 09:30, **+3 h over 289 fixes**.  The backward step also retraces 18
  timestamps; the duplicate and inversion counts are folded into the clock note, and
  no separate `duplicate`/`out_of_order` rows are emitted.
- **rename_stations** — every id renamed at run time (MUT01…MUT08) in `stations.csv`,
  data files and GPS files.  After mapping the ids back, all 28 rows and notes are
  identical to the base run (only the ids and the resulting row order differ): no
  detector depends on a station name.
- **delete_log** — `maintenance_log.md` removed.  `flags.csv` is byte-identical to the
  base run, proving the checker never reads the volunteer log.

All seven mutations pass.  No existing `qc/rules.py` threshold was changed; one general
exemption was added (`flatline_resolution_max_run = 36`).  The original pack now produces
**28 rows**, not 30: two S06 structural rows are folded into the clock row, one S08
inversion is folded into its duplicate row, the S08 resolution-capped rain run is no
longer a flatline, and S01 gains two common-mode keeps.  The two wind thresholds remain
general scale-error values, not offsets for these eight stations.  One honest limitation:
injecting a pressure step or wind scale changes the network reference, so an existing
peer correction can shift slightly (S02’s step note moved from +6.51 to +5.36 in the
S03-step copy; S07’s wind factor read 4.50 in the S02-scale copy).  The tests assert the
injected station and that originally healthy stations stay free of real faults; they do
not require pre-existing corrections on already-faulty peers to be invariant.

## Limitations

- No existing threshold in `qc/rules.py` was changed in this audit. A new `metadata_max_offset_deg = 0.01` threshold was added: healthy sites agree with GPS to ≤0.0001°, the suspect site differs by 0.184°, and 0.01° (~1 km) is loose enough for a survey/GPS offset but still catches a 20 km error. Two general wind thresholds were added during mutation testing (`wind_scale_factor = 1.8`, `wind_bin_rel_tolerance = 0.15`). The rain resolution cap adds `flatline_resolution_max_run = 36`; it is a general 6-hour cap, not a station or value exception. The factor test is multiplicative because a scale error is a ratio, not an additive offset.
- Common-mode `keep` rows are emitted for every follower, healthy or faulted. A station that fails to follow the event gets no keep, so its own fault row is not hidden; on this pack that is S03's temp flatline and S08's temp baseline across its gap.
- S08's 19×0.2 mm rain run is **exempt** as resolution capping: the value is S08's own smallest nonzero tip, the run is 19 samples (under the 36-sample cap), and every peer was wet in the window (peer sums 0.6–2.4 mm per 10 min; S08 totals 3.8 mm). A long run, a non-minimum value, or a dry network is still flagged, so a stuck gauge in dry weather is not hidden.
- S07's row now applies the **ratio-of-sums factor 3.63** and prints the median-of-ratios estimate **3.98** beside it (spread 0.35). The physical m/s→km/h conversion is **3.6**; the estimator range on these rows is **3.5–4.0**. If the hardware documentation fixes the unit conversion, 3.6 should win over the continuity fit.
- S05's metadata row is `keep`, not `correct`: the GPS median latitude repeats S04's install coordinate to 0.0001°, so the GPS cannot adjudicate itself. A site survey or a second receiver is required.
- S04's solar slope is measured on raw `temp_c` minus the masked network median, with no lapse correction: **−0.0000 → +0.0046 °C per W/m²**. Recon's lapse-corrected split at 15 Mar gave +0.0040; the two estimands differ by the correction and split point, not by the fault.
- S02's correction is **−6.51 hPa on the raw pressure column**. The sea-level-reduced step is +8.28 hPa; using that number on raw pressure would over-correct by ~1.8 hPa.
- S04's rain exclusion starts at **03-23 06:00**, one row after the genuine 05:50 tip, so the window contains **1501** dry samples rather than 1502. It now **extends through the 33.4 mm burst to 04-02 16:30**; the burst's total is real, only its timing is lost.
- S06's flag windows are in **corrected UTC**; the clock note names the logger stamp where the shift starts (10:10) so the correction can be audited. The duplicate and inversion counts are folded into that row.

## Flags.csv row ledger

Every row currently written by `python check.py pack`. “Finding” is the section above that explains it; all 28 rows are accounted for.

| # | flags.csv row (station, channel, window, issue, action) | Finding |
|---|---|---|
| 1 | S01 pressure 03-14 11:30, common_mode, keep | Common mode: 8 pressure keeps; clean control |
| 2 | S01 temp 03-20 12:50, common_mode, keep | Common mode: 6 temp keeps; clean control |
| 3 | S02 pressure 03-14 11:10, common_mode, keep | Common mode: 8 pressure keeps |
| 4 | S02 temp 03-20 12:10, common_mode, keep | Common mode: 6 temp keeps |
| 5 | S02 pressure 03-21 17:20 → 04-11 23:50, step, correct | S02 step +6.51 raw |
| 6 | S03 temp 03-05 14:20, sentinel, correct | S03 four sentinels |
| 7 | S03 temp 03-12 03:40, sentinel, correct | S03 four sentinels |
| 8 | S03 pressure 03-14 11:00, common_mode, keep | Common mode: 8 pressure keeps |
| 9 | S03 temp 03-18 06:00 → 03-21 14:00, flatline, exclude | S03 frozen 481 samples |
| 10 | S03 temp 04-02 22:10, sentinel, correct | S03 four sentinels |
| 11 | S03 temp 04-08 09:50, sentinel, correct | S03 four sentinels |
| 12 | S04 pressure 03-14 10:10, common_mode, keep | Common mode: 8 pressure keeps |
| 13 | S04 temp 03-18 00:00 → 04-11 23:50, solar_bias, exclude | S04 temp slope |
| 14 | S04 temp 03-20 12:30, common_mode, keep | Common mode: 6 temp keeps |
| 15 | S04 rain 03-23 06:00 → 04-02 16:30, dry_window, exclude | S04 rain, 1501 dry + burst |
| 16 | S05 metadata 03-01 00:00 → 04-11 23:50, metadata_mismatch, keep | S05 metadata |
| 17 | S05 RH 03-07 12:10 → 03-11 00:00, out_of_range, exclude | S05 451 RH samples |
| 18 | S05 pressure 03-14 12:00, common_mode, keep | Common mode: 8 pressure keeps |
| 19 | S05 temp 03-20 13:40, common_mode, keep | Common mode: 6 temp keeps |
| 20 | S06 pressure 03-14 12:10, common_mode, keep | Common mode: 8 pressure keeps |
| 21 | S06 temp 03-20 12:30, common_mode, keep | Common mode: 6 temp keeps |
| 22 | S06 all 03-24 16:10 → 04-11 23:50, clock_offset, correct | S06 +6 h clock; 36 duplicates + 1 inversion folded |
| 23 | S07 pressure 03-14 10:40, common_mode, keep | Common mode: 8 pressure keeps |
| 24 | S07 temp 03-20 11:40, common_mode, keep | Common mode: 6 temp keeps |
| 25 | S07 wind 03-26 12:50 → 04-11 23:50, scale_error, correct | S07 wind ×3.63 from sums |
| 26 | S08 pressure 03-14 11:00, common_mode, keep | Common mode: 8 pressure keeps |
| 27 | S08 all 03-16 14:00 → 03-18 01:30, gap, keep | S08 2150 min gap |
| 28 | S08 all 04-05 00:00 → 23:50, duplicate, correct | S08 144 duplicates + inversion folded |

## Round 2 changes (folding and evidence fixes)

Each change below has a dedicated test; no threshold was moved to make a row appear or disappear.

1. **Fold structural consequences into the cause.** Clock now runs before structure. A station with a `clock_offset` gets no separate `duplicate` or `out_of_order` rows: the clock note carries the duplicate count (timestamps and extra copies) and the inversion count. A non-clock station keeps one `duplicate` row and the inversion at the block join is folded into it; a genuine shuffle that spans more than one timestamp is still `out_of_order`. Every flag window is real UTC: the working copy carries corrected stamps in `orig_times`, and structure windows for a clock station are converted before writing.
   Tests: `tests/test_structure.py::test_inversion_at_a_duplicate_join_is_folded_into_the_duplicate_row`, `::test_clock_shifted_station_has_no_duplicate_or_out_of_order_rows`, `tests/test_agree.py::test_shifted_clock_same_agreement_results`, `tests/test_mutations.py::test_clock_step_is_found_and_gps_records_the_true_time`.

2. **Rain burst follows a dry window.** A post-window burst at or above `rain_burst_mm` extends the `dry_window` exclusion through its last wet sample. The note says the total is real rain and only the timing is lost. On the pack the row ends 04-02 16:30 instead of 16:00.
   Test: `tests/test_agree.py::test_rain_blockage_flagged_with_last_wet_start_and_burst`.

3. **Wind factor from ratio of sums.** The correction factor is the ratio of summed station wind to summed neighbour wind on each stable side; the median-of-per-row-ratios estimate is printed beside it with the spread between the two. The row starts at the first sample where the ratio departs (03-26 12:50) and states the break uncertainty (to 18:30); the factor applies only from that break. On the pack: sums ×3.63, medians ×3.98, spread 0.35.
   Tests: `tests/test_agree.py::test_wind_scale_detected_with_measured_factor`, `tests/test_mutations.py::test_scaled_wind_channel_is_found`.

4. **Rain flatline resolution cap.** A nonzero rain run is exempt only when its value is the station's own smallest nonzero tip, it is at most `flatline_resolution_max_run` samples, and at least half the peers recorded rain in the same window. This is general, not a 0.2 mm or S08 exception; a long run, a non-minimum value, or a dry network is still flagged. S08's 19×0.2 mm run is no longer a flatline.
   Tests: `tests/test_persist.py::test_short_resolution_capped_rain_run_with_wet_peers_not_flagged`, `::test_same_resolution_capped_run_is_flagged_when_the_network_is_dry`, `::test_long_rain_run_at_the_resolution_is_still_flagged`.

5. **Common mode keeps every follower.** Healthy followers now get one `keep` row at their largest excursion; a station that does not follow gets none, so its own fault row survives. S01, the clean control, now has two rows: pressure −22.5 hPa at 03-14 11:30 and temp −14.3 °C at 03-20 12:50. S03's temp (flatlined) and S08's temp (baseline across the gap) get no temp keep.
   Tests: `tests/test_agree.py::test_common_mode_keeps_healthy_followers_but_not_a_flatlined_station`, `::test_common_mode_keeps_a_healthy_follower`.
