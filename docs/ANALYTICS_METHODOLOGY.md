# Analytics Methodology

Every number the app shows or the AI coach discusses is computed by the
formulas in this document, implemented in `backend/app/analytics/`. Each
result carries the methodology version that produced it, so a result
can be reproduced exactly from the same input rows. **Changing any
formula, window, or threshold below requires bumping the version.**

Status: Milestone 3. All analytics are built: personal baselines
(`baseline-v1`), recent-vs-normal trends (`trend-v1`), workout
frequency and weekly volume (`workout-v2`), and running pace
(`running-v1`).

---

## Baselines — `baseline-v1`

### Metrics covered

| Metric | Daily value | Unit |
|---|---|---|
| `resting_heart_rate` | median of that local day's readings | bpm |
| `hrv` (SDNN) | median of that local day's readings | ms |
| `sleep_duration` | that night's stored total (one row per night) | minutes |
| `steps` | that day's stored total (one row per day) | count |

Not baselined in v1:
- `heart_rate` (raw samples), because resting heart rate is the
  meaningful baseline.
- `vo2_max`, because Apple estimates it only occasionally (a few times a
  month). A median of a handful of points isn't a baseline. It will be
  handled as a slow-moving trend later.
- `distance` and `active_minutes`. They're stored and shown, but not
  needed for the slice-1 baseline set.

**Why the median for point metrics:** a day can have several HRV
readings taken in different states (asleep, after a workout). The median
is robust to one unusual reading and doesn't depend on how many readings
happened to be taken.

### Day boundaries

A "day" is the user's **local** calendar day, using the timezone in
their profile (sent automatically from the phone).
- Daily totals (`steps`, `sleep_duration`) are already bucketed into
  local days/nights by the phone before upload. Sleep nights run noon
  to noon and are keyed by the evening's date.
- Point readings (`resting_heart_rate`, `hrv`) are grouped by the local
  date of their timestamp.

**Known limitation:** if the user travels across timezones, point
readings are grouped using the *current* profile timezone, not the
timezone they were in at the time. This is acceptable for v1.

### Window

- **28 complete days ending yesterday** (in the user's local time).
- Today is excluded because its totals are still accumulating; a
  half-finished day would drag a steps baseline down.

### Statistics (only from days that have data)

| Field | Formula |
|---|---|
| `median` | the baseline value |
| `p25`, `p75` | 25th / 75th percentile (inclusive method): the "typical range" |
| `mean` | arithmetic mean, for reference |
| `robust_sd` | 1.4826 × median absolute deviation (a standard-deviation estimate that one outlier day can't inflate) |
| `min`, `max` | extremes in the window |

Outputs are rounded to 1 decimal place.

### Coverage and confidence

`coverage_pct = days_with_data / 28 × 100`

| Days with data (of 28) | Status | Confidence |
|---|---|---|
| fewer than 14 | `insufficient_data`, **no baseline numbers returned** | — |
| 14 – 20 | `established` | `moderate` |
| 21 – 28 | `established` | `high` |

When data is insufficient, the daily values that *do* exist are still
returned, so the user can see what's there and how many more days are
needed. We never show a number dressed up as reliable when it isn't
(`PRODUCT_REQUIREMENTS.md` §6).

### Multiple sources

If more than one source platform (e.g. Apple Health and Health Connect)
has data for a metric in the window, v1 uses **one** source: the one
with the most days of data, with ties broken alphabetically by platform
name. Values from different sources are never mixed or summed, because
different devices measure differently. The chosen source is reported on
every baseline.

If the same source has more than one daily-total row for the same local
day (possible after a timezone change), the most recently received row
wins, because it's the freshest total.

### Provenance

Each baseline returns every daily value it used: the date, the value,
and how many raw readings it came from. This means every baseline can be
traced back to the stored measurements.

### Computation

Baselines are computed on request from stored measurements. The same
input rows plus the same version always give the same output. Results
aren't stored yet; snapshots will be saved in `personal_baselines` once
recommendations (Milestone 4) need to record the baseline they relied
on.

---

## Trends — `trend-v1`

**Question answered:** "Is this metric currently above, below, or in line
with my normal?"

### Metrics

The same four as `baseline-v1` (`resting_heart_rate`, `hrv`,
`sleep_duration`, `steps`), with the same daily values, local-day rules,
and single-source rule. One source is chosen across both windows
together, so the recent period and the reference period are always
from the same device type.

### Windows (never overlapping)

| Window | Days | Ends |
|---|---|---|
| **Recent** | 7 complete days | yesterday |
| **Reference** (the "normal" being compared against) | 28 days | the day before the recent window starts |

They don't overlap on purpose. If the recent week were part of its own
reference, any real change would partly cancel itself out. This means
the reference here is a different 28 days from the one on the Baselines
screen, which ends yesterday.

### Calculation

- `recent_median` = median of the recent window's daily values, so one
  unusual day can't flip the result.
- Reference statistics = `baseline-v1`'s `compute_stats` over the
  reference window (median, p25, p75, …).
- `direction`:
  - `above` if `recent_median > p75`
  - `below` if `recent_median < p25`
  - otherwise `in_line` (the boundaries count as in line)
- `change = recent_median − reference median`;
  `change_pct = change / reference median × 100`. Both are rounded to 1
  decimal place. `change_pct` is null if the reference median is 0.

Direction is reported neutrally ("above/below your typical range"). It
is **not** labelled good or bad, and it makes no health claim.

### Minimum data

| Window | Minimum days with data |
|---|---|
| Recent | 4 of 7 |
| Reference | 14 of 28 (same as `baseline-v1`) |

If either window falls short, `status = insufficient_data` and
`direction`, `change` and `change_pct` are null. `insufficient_reason`
says which window was short (`recent`, `reference`, or `both`). The
recent median is still reported when the recent window has enough data,
even if the reference doesn't.

### Provenance

Every daily value from both windows (35 days at most) is returned with
each trend.

---

## Workout frequency and weekly volume — `workout-v2`

**Version history:** `workout-v1` counted every stored workout.
`workout-v2` (8 Dec 2026) first removes overlapping duplicate recordings
of the same session (see "Overlapping duplicate workouts" below). Real
data showed one run recorded twice, which inflated last week's count
and minutes. Everything else is unchanged from v1.

**Questions answered:** "How often do I usually work out, and for how
long?" and "Was last week above, below, or in line with that?"

### Weeks

- Weeks are **7-day blocks ending yesterday**: last week is the 7 days
  ending yesterday, the week before is the 7 days before that, and so
  on. This lines up with the `trend-v1` windows. Calendar weeks aren't
  used, because the current calendar week is always incomplete.
- 8 weeks are returned for display. A workout belongs to the week of
  its **local start date**.

### Measures

| Measure | Weekly value | Unit |
|---|---|---|
| `workouts_per_week` | number of workouts | count |
| `minutes_per_week` | total workout duration | minutes |

Minutes is the volume measure because it applies to every workout type,
including strength workouts, which have no distance. Each week also
reports total distance and per-type breakdowns (count, minutes,
distance) for display. Those aren't baselined.

### Coverage: "didn't work out" vs. "wasn't wearing the watch"

A week with no workouts is only a real zero if the wearable was
actually being worn. Otherwise it would drag the user's normal down
with weeks that were never tracked.

- A **tracked day** is a local day with at least one `heart_rate`
  reading from the chosen source. Heart rate only comes from a worn
  wearable.
- A week is **covered** if it has at least **4 tracked days**.
  Uncovered weeks are **excluded** from baselines and trends. They are
  not counted as zero, and any workouts in them are still listed.

**Limitation:** if someone logs workouts without a heart-rate wearable
(e.g. iPhone only), every week is uncovered and they get no workout
baseline. That's acceptable for the MVP.

### Baseline (last 4 weeks)

| Covered weeks out of the last 4 | Status | Confidence |
|---|---|---|
| fewer than 3 | `insufficient_data`, no numbers | — |
| 3 | `established` | `moderate` |
| 4 | `established` | `high` |

Statistics are `baseline-v1`'s `compute_stats` over the covered weekly
values (median, p25, p75, …).

### Trend (last week vs. the 4 weeks before)

- Recent value = last week's value. Last week must be covered.
- Reference = the 4 weeks before last week (never overlapping it), with
  at least 3 covered.
- `direction`, `change` and `change_pct` use the same rules as
  `trend-v1`: compare with p25/p75, boundaries inclusive, neutral
  wording. `change_pct` is null when the reference median is 0.
- `trend_insufficient_reason` is `recent`, `reference`, or `both`. Last
  week's value is still reported when it's covered.

### Sources

One source is used: the platform with the most workouts across the 8
weeks, ties broken alphabetically. If there are no workouts at all, the
source with the most tracked days is used. Tracked days come **only**
from the chosen source's heart-rate readings. Workouts from different
platforms are never combined, because the same session could be
recorded twice.

### Provenance

Every week lists its workout IDs, its tracked-day count, and whether it
was covered.

---

## Overlapping duplicate workouts

Two apps can each save the same session to Apple Health. Each record
gets its own ID, so ingestion stores both. Analytics then has to count
the session **once**.

- **Duplicate:** two workouts of the **same type** from the **same
  platform** whose time ranges overlap by at least **50% of the shorter
  one**. Overlaps chain together, so three mutually overlapping records
  form one session.
- **Which record is kept:**
  - If the records have distance, the one with the **highest average
    speed** (distance ÷ duration). A record with about the same distance
    plus extra time means a session left running (warm-up, standing
    around, an app not stopped).
  - If they have no distance (e.g. strength), the **longest** one.
  - Ties go to the earlier start, then the lower ID, so the result
    doesn't depend on input order.
- Stored rows are **never** changed or deleted. Excluded records are
  reported (`duplicates_excluded` per week; `excluded_reason =
  "duplicate"` plus `duplicate_of` per run).
- Different workout types that overlap (e.g. a walk recorded during a
  run) are **not** treated as duplicates in v1.

**Example (made-up values):** a 60-minute "run" (5.2 km, 11:32/km) fully
contains a 30-minute run (5.0 km, 6:00/km). They are one session saved by
two apps, and the highest-speed rule keeps the 30-minute run.

**Known gap:** ingestion doesn't record which *app* wrote a HealthKit
workout. If it did, a future version could prefer a specific app
instead of relying on speed.

---

## Running pace — `running-v1`

### What counts as a run

- `workout_type = "run"`, with a distance and a duration.
- Overlapping duplicates are removed first (see above).
- **Pace** = duration (seconds) ÷ distance (km), so lower means faster.
  Pace is derived, never stored (`DATA_DICTIONARY.md`).
- A run is excluded from pace statistics, but still listed with a
  reason, if it:
  - is a `duplicate` of another recording
  - has `no_distance`
  - is `too_short` (under 1 km, where GPS error dominates)
  - has an `implausible_pace` outside 2:30–15:00 /km, which points to a
    recording problem

### Windows (all end yesterday, local time)

| Purpose | Window | Minimum included runs |
|---|---|---|
| Listed runs | last 56 days | — |
| Baseline | last 28 days | 3 (moderate), 6 or more (high) |
| Trend: recent | last 14 days | 2 |
| Trend: reference | the 28 days before the recent window | 3 |

The trend windows are wider than `trend-v1`'s 7 days because runs are
sparse. A typical runner has 0–2 runs in any 7-day window, which is too
few for a stable median.

### Calculation

- Baseline = `compute_stats` over the included runs' paces (median,
  p25, p75, …). The median distance of those runs is reported as
  context.
- Trend:
  - `recent_median_pace` = median pace of the recent window.
  - The reference is compared using pace-aware labels: `faster` if
    recent < p25, `slower` if recent > p75, otherwise `in_line`
    (boundaries inclusive).
  - `change_s_per_km = recent − reference median`; negative means
    faster.
- One source is used: the platform with the most runs in the listed
  window, ties broken alphabetically.

### Known limitation

Runs of different distances and intensities are pooled. An easy long
run and a short fast run both feed the same median. Separating by
distance band or effort is future work and would need more runs per
user than the MVP can expect.

