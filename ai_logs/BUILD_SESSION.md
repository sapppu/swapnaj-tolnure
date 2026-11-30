# Build session — step detector

Exported 2026-11-30 from DeepAI thread `3533df43-ba2c-4dae-a115-cd698a987b5d`.
This is the verbatim text of the step-detector exchange (2026-11-28 17:02–17:19 UTC);
tool-call arguments and outputs are not included.

---

## 2026-11-28 17:02:44.479 UTC — user

Implement qc/persist.py: flatline (>= N identical samples from RULES, exempting zeros in
ghi_wm2 and rain_mm, with capped runs in wind_dir_deg allowed) -> exclude the run; and step
(rolling-median change > k x MAD that persists) -> correct by the MEASURED step size printed
in the note, never a hardcoded number. Add tests for both, including that a natural
zero-run in rain is NOT flagged. Verify: S03's frozen temp window appears, and the S02
pressure step is detected with its measured size.
```
Done when: S03 flatline and S02 step both in flags.csv with measured numbers.

## 2026-11-28 17:04:56.317 UTC — assistant

Prompt 4. Before writing the detector, two quick measurements decide design details: whether healthy stations show long `wind_dir_deg` runs (capped-sensor exemption) and what the shared 03-01 GHI run's value is (common-mode suppression):

## 2026-11-28 17:07:01.815 UTC — assistant

Long-run evidence is in: healthy stations cap at 3–9 identical samples everywhere except zeros (`rain_mm` runs of 1000+, the shared 67-zero GHI run — already exempt as zeros). So `wind_dir_deg` needs an explicit calm-vane exemption, and the S05 21-sample RH flatline sits *inside* the physics exclusion — I'll pass earlier stages' flags into `persist` so one fault gets one row. Adding shared cadence helper to `load.py` first:

## 2026-11-28 17:07:26.598 UTC — assistant

Now the RULES additions and the full `qc/persist.py`:

## 2026-11-28 17:09:35.708 UTC — assistant

Now update `check.py` to pass accumulated flags to stages that accept them:

## 2026-11-28 17:09:48.475 UTC — assistant

Now the tests for both detectors:

## 2026-11-28 17:10:24.574 UTC — assistant

Both failures are bad test data, not detector bugs: the "rain" test accidentally had a 40-sample flat `temp_c` (correctly flagged!), and the "short bump" test's +5 level actually persists 6.6 h overall (with a 1 h dip inside), so flagging it is defensible. Tightening the tests to what they meant to check:

## 2026-11-28 17:11:07.788 UTC — assistant

Warm-up: the flatline side is correct (S03 frozen window exact; the RH-in-exclusion suppression works; zeros exempt). But the **step detector fired 16 false positives** — raw 3h-block medians see the diurnal cycle (16 °C evening→night changes) and weather fronts as "steps". The principled fix: a *sensor* step moves the station **relative to the network** — measure the step on the station-minus-network residual series, not the raw series. Rewriting `_steps`:

## 2026-11-28 17:11:39.349 UTC — assistant

Now rewrite the step tests around a multi-station pack (residuals need peers):

## 2026-11-28 17:12:12.504 UTC — assistant

All 44 tests pass. Now the real verification against the pack:

## 2026-11-28 17:12:31.217 UTC — assistant

Better — flatline/uniform rows untouched — but two problems: the S02 03-21 step is now *not* detected, and residual temp/pressure still fire at record start everywhere (the residual itself has a diurnal/seasonal structure: mountain stations run colder at night relative to the network). Debugging the S02 residual directly:

## 2026-11-28 17:12:59.219 UTC — assistant

The S02 residual is textbook (+8.3 jump in one sample, dr-MAD 0.1) yet no event — and S01's temp resid only drifts 1.6 °C day/night, yet "+5.65" fired. Instrumenting `_step_events` on the real series to find the logic gap:

## 2026-11-28 17:13:55.031 UTC — assistant

The diagnosis is clear from the debug output: the station-minus-network residual carries legitimate, slowly-wandering site noise (S02's resid IQR is 7.7 hPa), so *any* 3h-block comparison fires constantly, while real daily-scale persistence is what distinguishes S02's board swap. The robust design: **change-point on daily-residual medians** (immune to diurnal phase, weather-day wander), then localize the exact jump sample inside the transition, requiring the shift to persist for days. Rewriting the step section:

## 2026-11-28 17:14:22.737 UTC — assistant

Update RULES for the day-based keys and refresh the step tests to the new semantics:

## 2026-11-28 17:14:38.530 UTC — assistant

The new design needs longer test records (persistence = days) and one more rule: a step *into* a flatline is the same fault (S03's freeze) — the step boundary falls inside the flatline window, so it must be suppressed there. Adding that guard and rewriting the step tests:

## 2026-11-28 17:16:16.420 UTC — assistant

Two bugs surfaced: (a) the persistence check can fire a boundary *early* (the 3-day post median already contains the shifted days even though the boundary day itself didn't change), and (b) with a correct boundary, dedupe/localization needs the day-to-day condition. Fixing `_step_boundaries` to require the change at the boundary itself, with cluster dedupe:

## 2026-11-28 17:16:39.875 UTC — assistant

`sigma == 0` on a deterministic series — the guard eats the true step. Adding a scale fallback:

## 2026-11-28 17:17:08.755 UTC — assistant

Massive improvement — S02's step is **detected at exactly 2025-03-21 17:20**. But the same event now leaks into S04/S05: the network *median* of raw pressures isn't rank-robust — S02 jumping +8.3 hPa crossed other stations' levels and dragged the whole network reference up ~7 hPa with it. Switching the reference to a leave-one-out **mean** (a single station's jump then shifts everyone's residual by only 8/7 ≈ 1.2 hPa, below threshold):

## 2026-11-28 17:17:56.169 UTC — assistant

The leave-one-out mean still leaks the fault into peers (P0–P2 each "step" +1.17 = X's fault÷3). Which reference statistic actually behaves best? Let me experiment directly on the pack — median-of-others vs mean-of-others — and count flags:

## 2026-11-28 17:18:14.705 UTC — assistant

Mean-of-others is the winner on real data: the S02 17:20 step survives, the rank-flip leak into S04/S05 vanishes, and the S03 freeze double-boundary is handled by my flatline-window skip. The test failures are because my peer series had unrealistically tiny noise (σ≈0.05 vs the pack's σ≈0.8), making the /3 leak look huge. Giving peers realistic day-scale wander:

## 2026-11-28 17:18:33.442 UTC — assistant

Pack output is now clean — 9 flags, every row matching findings.md. Debugging the two remaining test scenarios:

## 2026-11-28 17:18:55.575 UTC — assistant

The leak is information-theoretically visible in the test data (peers genuinely read −2.67 vs the network). The principle that resolves it is the plan's common-mode rule: **a change hitting several stations at the same instant is one network event — keep only the dominant mover, drop same-sign clusters entirely.** Restructuring: `_steps` emits raw events, `run()` filters reference-leak clusters, then assembles windows:

## 2026-11-28 17:19:19.886 UTC — assistant

Prompt 4 complete — **S03's frozen-window and S02's step both appear with measured numbers**, 45 tests green, and the pack output matches `notes/findings.md` (9 flags, S01 healthy and clean). Recording the detector decisions in findings.md for the tune pass:

## 2026-11-28 17:19:29.373 UTC — assistant

Prompt 4 done. **All 45 tests pass, and `python check.py pack` produces 9 flags with S03's flatline and S02's step both showing measured numbers:**

```
S02,pressure_hpa,2025-03-21 17:20,2025-04-11 23:50,step,correct,"level shifts +6.58 against the network at 2025-03-21 17:20; -6.58 applied..."
S03,temp_c,2025-03-18 06:00,2025-03-21 14:00,flatline,exclude,"identical 6.5 for 481 consecutive sample(s)..."
```

**What the step detector taught us along the way** (all recorded in `notes/findings.md` → "Detector build notes"):

1. **Raw-series blocks fire on the diurnal cycle** — 16 false positives ("−16 °C at sunset" everywhere). 
2. **Naive residuals still fire** — site-level wander (S02's resid IQR is 7.7 hPa) defeats 3-hour block verification.
3. **Final design**: change-point on *daily residual medians* (vs leave-one-out mean of peers), boundary must clear 4×MAD of day-to-day changes **and persist 3 days**, exact jump sample localized inside the boundary day-pair, size measured from data.
4. **Median was the wrong network reference** — with raw pressures spread 60 hPa, S02's +8.3 jump flipped which station carries the median, falsely stepping S04/S05 by −6 hPa. Against a mean, a single fault moves peers by only step/(n−1).
5. **Reference-leak filter**: when one event lands on several stations at once, all-same-sign = network event (drop), one mover ~ (n−1)× larger and opposite-signed = keep the mover (its echo on peers is dropped, exactly what the S03-freeze test exercises).

**Flatline**: zeros exempt in ghi/rain (the 03-01 shared zero-GHI run), `wind_dir_deg` exempt (resting vane), common-mode runs at ≥ half the network suppressed, and a run inside physics' already-excluded window is dropped (one fault, one row — S05's 21-sample 104 % run).

Two honest open questions logged for the tuning prompt rather than silently patched: the S08 rain 0.2-mm×19 flatline (drizzle capping?) and the step-size convention (+6.58 vs recon's +8.28 — both measured, one to be standardised). Ready for prompt 5 (GPS clock check).
