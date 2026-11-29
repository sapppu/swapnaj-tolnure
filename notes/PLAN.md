# Plumbline — build plan

Plan, not code. Sized for ~11 hours of the 48-hour window. `PLANNING_SESSION.md` is the planning-session summary; this file is what you execute.

> Every number below was checked against the files in `pack/` before it went in. The station verdicts are still **priors** — re-derive each one in recon, and let the data win when it disagrees, including when the code is what is wrong.

---

## 0. What is actually graded

| Criterion | How you satisfy it | Where the reviewer sees it |
|---|---|---|
| Generalises to an unseen pack | No station ID in any rule; a mutated pack re-run with the same command | `tests/mutate_pack.py`, and the demo in the video |
| Reasons in units | Every flag carries a number, a threshold, a direction | `flags.csv` notes and `report.html` |
| Found the real story | Convert the maintenance log from local time to UTC | `DECISIONS.md` |
| Writes for a human | 2 A4 pages, no jargon, one site visit recommended | `report.html` |
| Shows your hand | Layout and prose authored by you; only the numbers come from code | `report.html`, visibly |
| Shows judgement | Least-certain call named, AI error admitted | `DECISIONS.md` Q2 and Q3 |
| Process is visible | Dead ends kept, timestamps intact | `ai_logs/` |

---

## 1. Name

**Plumbline** — the tool you hold against a wall to find out whether it is true. One word, about measurement rather than weather, unclaimed by the obvious competitors.

Alternatives: **Ridgeline Watch** (safe, flatters the company, generic) and **Station Canary** (memorable, a little cute).

The GitHub repo must still be `firstname-lastname`. The product name goes in the README title and the report header, nowhere structural.

---

## 2. The contract

```
python check.py <pack_dir>
```

Reads the pack folder, writes `flags.csv` **into the folder you run it from** — the repository root, where the brief expects it.

### Columns, verbatim from the brief

```
station_id,channel,start_utc,end_utc,issue,action,note
```

| Column | Rule |
|---|---|
| `station_id` | `S01` … `S08`, from `stations.csv` |
| `channel` | a column name from the data file, or `all`, or `metadata`. The vocabulary is `temp_c`, `rh_pct`, `pressure_hpa`, `wind_kmh`, `wind_dir_deg`, `rain_mm`, `ghi_wm2`, plus `all` and `metadata`. Nothing else. No `temperature`, no `pressure`. Timestamp faults use `all`. |
| `start_utc`, `end_utc` | both filled on **every** row, `YYYY-MM-DD HH:MM`, UTC, no `T`, no `Z`. First and last affected sample. An instantaneous event repeats its start. |
| `issue` | a few words, lowercase |
| `action` | `exclude`, `correct` or `keep` — `keep` means *looks odd but is real*, which is a finding, not padding |
| `note` | one sentence of evidence; if `correct`, say how |

```
S02,pressure_hpa,2025-03-21 17:20,2025-04-11 23:50,step,correct,"+7.9 hPa against the 7-station mean at 17:20; -7.9 applied to every later row"
S03,temp_c,2025-03-18 06:00,2025-03-21 14:00,flatline,exclude,"frozen at 6.5 C for 481 consecutive samples"
S05,rh_pct,2025-03-07 12:10,2025-03-11 00:00,out_of_range,exclude,"451 samples above 100 pct, peak 105 pct"
S06,all,2025-03-24 16:10,2025-04-11 23:50,clock_offset,correct,"logged 10:10-17:50 on local time; +6 h applied, 36 duplicate timestamps dropped"
S07,wind_kmh,2025-03-26 15:10,2025-04-11 23:50,scale_error,correct,"ratio to 7-station mean constant at 0.264 across all wind speeds; x3.6 applied"
```

Rules that matter more than they look:

- **Both timestamps, always.** The easiest way to fail a format check is a blank `end_utc` on a step or a fault that runs to the end of the record. "Until the end of the record" means that station file last timestamp.
- **Estimate, do not assume.** The S02 step is +7.94 hPa, not 8; the S07 ratio is 0.264, not 0.25. Compute both in code and print the measured value in the note.
- **Pick a timeline for S06 and say which.** The log is in local time; `flags.csv` must be UTC. Report the *corrected* window (16:10 to 23:50) and note what the file says. Do not mix the two in one file.
- One row per contiguous window per channel per station. Merge adjacent samples.
- There is **no dewpoint column**. A dewpoint-versus-temperature check is derived from `temp_c` and `rh_pct`, so it is reported on `rh_pct`.
- Exit 0 on success; non-zero with one line on stderr for a malformed pack.

### Where things land

```
firstname-lastname/          <- repository root, and the working directory
  flags.csv                  <- written by check.py
  report.html                <- at the root, as the brief asks
  check.py  qc/  tests/  ai_logs/  DECISIONS.md  README.md
  report/template.html       <- your design, filled by qc/report.py into ../report.html
```

### The maintenance log is corroboration, not input

`check.py` must run on a pack with no log, or a log in a different format. Nothing in the detection path reads it.

- Do not hardcode UTC−6. Either infer the offset from an event that appears in both places (the S02 swap, the S06 reboot), or state it as an assumption in `DECISIONS.md` and in the code comment.
- The log is for turning "a step exists" into "a board was swapped", and for the report narrative. If it is missing, the flags should be identical.

---

## 3. Repository layout

```
  qc/
    load.py        stations.csv + data/*.csv + gps/*.nmea -> Station objects
    rules.py       every threshold in one dict
    structure.py   duplicates, gaps, ordering, cadence
    physics.py     RH>100, pressure sanity against elevation, GHI-versus-noon
    persist.py     flatlines, sentinels, steps
    agree.py       change-points in station-minus-network residuals, wind ratio, rain divergence, common mode
    clock.py       GPS time minus logger time
    evidence.py    Flag -> flags.csv rows, window merging
    report.py      fills report/template.html into report.html
```

Every file under about 200 lines. A reviewer opening `agree.py` sees one idea.

---

## 4. Detectors

All thresholds in `qc/rules.py`. These are starting values; tune once, write down why, never tune to match a table.

**Build order is priority order.** About fourteen detectors in three hours is optimistic. Build down the list and stop at the last tier you finished; the first eight produced every confirmed finding in this pack.

| Tier | Family | Test | Channel | Action |
|---|---|---|---|---|
| 1 | Structure | duplicate timestamp | `all` | `correct`, drop the copy |
| 1 | Structure | gap > 30 min | `all` | `keep` |
| 1 | Structure | timestamp decreases | `all` | `correct`, sort |
| 1 | Physics | `rh_pct` above 100.05 | `rh_pct` | `exclude` until it returns under 100 |
| 1 | Persistence | flatline: ≥ 18 identical samples, **exempting zeros in `ghi_wm2` and `rain_mm`** and capped runs in `wind_dir_deg` | that channel | `exclude` the run |
| 1 | Persistence | step: rolling-median change > 4× MAD, persisting 3 h | any | `correct` by the measured step |
| 2 | Clock | GPS − logger ≈ a whole number of hours for 100+ samples | `all` | `correct` by the offset, then dedupe |
| 2 | Agreement | wind ratio to the network constant across wind-speed bins, and ≠ 1 | `wind_kmh` | `correct` by 1/ratio |
| 2 | Agreement | rain: cumulative station minus cumulative network median exceeds 5 mm and keeps growing | `rain_mm` | `exclude` the dry window |
| 3 | Physics | residual temperature slope against GHI (see below) | `temp_c` | `correct` by slope × GHI, or `exclude` daytime |
| 3 | Persistence | sentinel: one isolated sample far from both neighbours **and** outside the station's own 0.1–99.9 percentile band | any | `correct` to missing |
| 3 | Agreement | change-point in the station-minus-network residual, not its level | `temp_c`, `pressure_hpa` | `correct` by the new offset |
| 3 | Common mode | anomaly appears at most stations at once (14 Mar pressure low, 19 Mar cold snap) | any | suppressor, not a row: excuse the station flag; emit `keep` only for the largest excursion per station |
| 4 | Cut first | derived dewpoint, rain-in-sun | — | not needed for any fault in this pack |

### Three rules that will bite if written naively

**Never threshold an absolute residual.** A sea-level-reduced pressure difference flags high and oddly sited stations constantly (S01 scatters with sd 5 hPa against the network despite being healthy), and a lapse-corrected temperature difference flags S05 about +1.7 °C all period. Compare each station **to its own baseline** and look for a change — a step, a drift, a slope — not for a level.

**The wind test is a constancy test, not a level test.** A stalled or sticky anemometer under-reads more at low wind speeds; a unit error under-reads by the same factor everywhere. Bin the ratio by the neighbour mean and check it is flat. In this pack the post-break ratio is 0.24 to 0.29 in every well-populated bin, and a slope through the origin gives 0.269 — which is 1/3.7, near enough to the 3.6 between m/s and km/h that the right action is `correct` (×3.6), not `exclude`.

**The S04 temperature fault is a slope, not an offset.** Against the lapse-corrected network, S04 residual has no GHI relationship before 15 March (slope −0.00005 °C per W/m², residual +0.78 all day) and a clear one after (+0.0038 °C per W/m²: +0.7 at night, +1.6 at GHI 100–400, +2.8 at 400–700, +3.7 above 700). A constant-offset rule would fire late and then "correct" by the wrong amount. Detect the slope; the cause is plausible too (the screen moved when the fence was repainted).

---

## 5. The eleven hours

| # | Block | h | Concrete output | Done when |
|---|---|---|---|---|
| 0 | Setup | 0.5 | Repo `firstname-lastname`, `.gitignore`, `check.py` writing a header-only `flags.csv`, first `ai_logs/` export | `python check.py pack/` runs on a fresh clone |
| 1 | Recon | 2.0 | `notes/findings.md`: one plot per channel per station, and each §7 hypothesis marked **confirmed, refuted or modified, with the evidence** | Every hypothesis has a verdict and a number |
| 2 | Design | 1.5 | `qc/rules.py`, tests written and failing | `pytest` is red for the right reasons |
| 3 | Build | 3.0 | `load.py`, then tiers 1 to 3 from §4 in order | `flags.csv` matches `findings.md` row for row |
| 4 | Harden | 1.5 | `tests/mutate_pack.py`: shift a step, plant a flatline, duplicate a day, scale a channel | Injected faults found, no new false positives |
| 5 | Report | 1.5 | `report/template.html` authored by you; `report.py` fills grid and counts into root `report.html` | Exactly 2 A4 pages, nothing reads like a template |
| 6 | Ship | 1.0 | `DECISIONS.md`, `ai_logs/`, 3-minute video, README four lines | The link opens in a private window |

---

## 6. Tools, all free

| Tool | Use | Note |
|---|---|---|
| Python 3.11 stdlib (`csv`, `datetime`, `statistics`, `math`, `argparse`) | the checker | one command, zero installs |
| pytest | detector tests | dev only |
| uv | throwaway venv for pandas and matplotlib | never imported by `check.py` |
| matplotlib | eyeballing channels in recon | fastest way to find steps and flatlines |
| Git and GitHub | versioning and submission | public repo `firstname-lastname` |
| HTML + inline SVG + `@page` CSS | the report | prints to A4 from any browser |
| OBS Studio or Loom | the 3-minute recording | OBS has no watermark |

---

## 7. Hypotheses to test, not answers

Checked against the files where marked; the rest is a prior. If the data disagrees, the data wins.

| Station | Hypothesis | Fastest test |
|---|---|---|
| S01 Saddle Ridge | healthy control; noisiest pressure, a few bad NMEA checksums | is every channel inside the network envelope once its own sd is allowed for? |
| S02 North Mesa | sea-level pressure steps **+7.94 hPa** at 03-21 17:20 (offset goes −0.8 to +7.1) | diff against the other seven, sea-level reduced, plotted over time |
| S03 Valley Library | `temp_c` frozen at 6.5 °C for **481** samples, 03-18 06:00 to 03-21 14:00; four isolated spikes | longest run of identical consecutive values |
| S04 Foothills Garden | rain tracks the network until 23 Mar, then none while the network gets 30 mm (29 Mar to 1 Apr); then **33.4 mm in 20 min** at 04-02 16:10–16:30 with GHI 644–662 and RH 28–32 % | **cumulative** rain against the network median, plus every nonzero 10-minute row |
| S04 again | temperature bias grows with sunlight after 15 Mar (+0.0038 °C per W/m²) and is flat before | regress the lapse-corrected residual on GHI, before and after 15 Mar |
| S05 Eastside Rec | `rh_pct` above 100 for **451** samples, 03-07 12:10 to 03-11 00:00; metadata lat 39.57 vs GPS 39.7539 | `max(rh_pct)` per station per day |
| S06 South Hills Fire | clock reverts to local at the 03-24 reboot; 36 duplicate timestamps 10:10 to 16:00; last row 17:50 against 23:50 elsewhere | daily GHI timing per station, plotted over time |
| S07 Riverbend Farm | wind ratio drops from 1.00 to 0.264 at **26 Mar ~15:00** and stays flat across all wind speeds | ratio versus neighbour mean, binned by speed |
| S08 Plains Grange | 36 h gap 03-16 13:50 to 03-18 01:40; the whole 04-05 day duplicated after 04-11 | interval histogram, duplicate row count |

### When the code disagrees with this table

Neither side wins by default. Go to the raw rows, print them, and record in `ai_logs/` what you saw. A hypothesis that dies in recon is a good day, not a bug — and a hypothesis that survives untouched deserves a second look.

---

## 8. What DECISIONS.md has to be able to defend

The brief: *write this part yourself, we will talk it through with you.* This section is a checklist, not text to copy.

### 8.1 The visit (Q1)

Choose on what one hour of technician time can actually fix. Be ready to say what they touch first, what they bring, and why the runner-up is worse value.

### 8.2 The least certain call (Q2)

A real row from your own `flags.csv`. The live candidates in this pack: where exactly the S04 rain exclusion starts, and whether the S04 temperature slope should be corrected or excluded. Name the one measurement that would settle it.

### 8.3 Where the AI was wrong (Q3)

Keep them in `ai_logs/` as they happen. There are ready-made examples in `PLANNING_SESSION.md` — a wrong sampling interval, a wrong rain total, a night-time GHI claim that the data does not support — but yours will be better, and a reconstructed one reads like one.

### 8.4 Five hundred stations (Q4)

What survives without a human reading every flag, what gets demoted to a trend, and what you would refuse to automate.

### 8.5 Solar noon at S04, 20 March 2025 (Q5)

**Method, three lines.**

1. Solar noon is when UTC is 12:00 minus longitude/15. West is negative, so at −105.146: 12:00 + 7.010 h = **19:00.6 UTC**.
2. Add the equation of time, about −7 minutes on 20 March: **19:08 UTC**.
3. That is 13:08 MDT (UTC−6), what the coordinator clock shows.

**What it is useful for here.**

It is the only independent clock in the pack. It says when the sunlight channel *should* start, peak and stop, and it turns "this station looks odd" into "this station is six hours out". S06 is the case that matters: from 25 March its GHI peaks at 12:00–13:30 while every peer peaks between 18:20 and 20:50.

**How the data compares — measured, and worth stating precisely.**

- **Do not use the daily maximum.** It is noisy: on 20 March it lands anywhere from 19:20 to 21:20 across the eight stations, a spread of two hours.
- **Use the whole daylight curve.** Over a solar day (10:00 to 10:00 next day) the GHI-weighted centroid is 18:49–19:11 across the network, and **19:11 at S04** against the hand figure of 19:08. Three minutes.
- **Beware the calendar-day centroid.** Taking 00:00 to 23:50 cuts the solar day in half and pulls the answer about half an hour early (18:37 at S04). If you quote a centroid, quote the window with it.
- **Night-time GHI is zero.** Deep-night GHI never exceeds 3 to 4 W/m² at any station except S06, so there is no night-light artefact to explain — and no reason to write one up.

---

## 9. Gate before submitting

- [x] `python check.py pack/` works from any working directory on a clean machine
- [x] `flags.csv` and `report.html` are at the repository root
- [x] no station ID anywhere in `qc/` (grep for `S0` returns comments only)
- [x] the mutated pack still produces a correct `flags.csv`, with no code change
- [x] `channel` is only ever a data column name, `all`, or `metadata`
- [x] every row has both timestamps, `YYYY-MM-DD HH:MM`, no `T`, no `Z`
- [x] `action` is only `exclude`, `correct`, `keep`
- [x] no hardcoded offset, step size or sentinel list: all measured
- [x] the checker runs unchanged on a pack whose `maintenance_log.md` is deleted
- [x] all twelve maintenance notes are matched to a finding or explicitly dismissed
- [ ] `report.html` is exactly two A4 pages, and its prose is yours
- [ ] `DECISIONS.md` answers all five questions, under 1.5 pages, in your own words
- [x] `ai_logs/` contains the dead ends and the prompts
- [ ] `pack/` is in `.gitignore` and `git status` is clean of data files
- [x] README starts with the four required lines and the `Run:` command is copy-pasteable
- [ ] the video is under three minutes, shows the command and the report
- [ ] the repo is public and named `firstname-lastname`

---

## 10. Risks, and the cheap way out of each

- **NMEA parsing eats an afternoon.** Cap it at 30 minutes. GPS is only needed for the clock cross-check; if it stalls, fall back to the GHI timing and say so.
- **Fourteen detectors in three hours.** Build in tier order, stop when the clock says so, and say in the README what you left out.
- **A single big script.** Modules from the first commit.
- **Overfitting to eight stations, or to this document.** The mutate test is the antidote. If you are nudging a threshold until a table matches, re-read the raw rows.
- **A report that looks machine-made.** Design, headings and the recommendation are yours; the code fills numbers only.
- **Borrowed conclusions in `DECISIONS.md`.** If you cannot defend a sentence from your own evidence, cut it.
- **The pack leaking into Git.** `.gitignore` first, `git status` before every commit. Sharing it fails the brief outright.
