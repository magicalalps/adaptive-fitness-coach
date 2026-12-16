# Project Status — Adaptive AI Fitness Coach

*Last updated: 8 December 2026*

> This is the plain-language summary. Technical detail (file paths, exact
> errors, workarounds, test evidence) lives in
> [`ENGINEERING_LOG.md`](ENGINEERING_LOG.md).

## In one paragraph

The app can now pull your health data from Apple Health on a real iPhone,
send it securely to our own server, store it cleanly, and show it back to
you. It has also started to understand **your personal normal**: it
calculates a baseline for resting heart rate, HRV, sleep, and steps,
shows whether your last week is above, below, or in line with that
normal, tracks how often and how long you work out and your running
pace, and says honestly when there isn't enough data yet. Next come
recommendations (Milestone 4).

## Progress at a glance

| # | Milestone | Status |
|---|---|---|
| 0 | Project foundation (architecture, plans) | ✅ Done |
| 1 | App foundation (accounts, goals, basic app) | ✅ Done |
| 2 | Apple Health integration | ✅ Done — tested on a real iPhone |
| 3 | Fitness analytics (your baselines and trends) | 🔨 All parts built and tested; final on-phone check pending |
| 4 | AI coaching (explanations and recommendations) | Not started |
| 5 | Adaptive feedback (learning from what actually happened) | Not started |
| 6 | Controlled release to real users | Not started |

Android (Health Connect) support is postponed. Apple came first because
the main test phone is an iPhone. The app was designed so Android can be
added later without redoing the backend.

## What works today

**On the phone**
- Create an account, log in, and stay logged in (sessions refresh
  automatically in the background).
- Set fitness goals (e.g. improve running time, general fitness).
- Connect Apple Health. The app asks for read-only permission and
  never writes anything back to Health.
- First connection imports the last 30 days of data. After that, **Sync
  now** fetches anything new.
- **View synced data** shows exactly what came from Apple Health:
  - one card per measurement type, showing the latest value, how many
    records, the date range, and the device;
  - tap a card to scroll through every reading, newest first;
  - your recent workouts with duration, distance, and average heart rate.
- **Your baselines** shows your personal normal for each metric (see
  below), with a confidence label and the exact daily values it was
  built from.
- **Your trends** shows, for each metric, whether your last 7 days are
  above, below, or in line with your normal, with a 5-week chart that
  shades your typical range.
- **Your workouts** shows your normal number of workouts and workout
  minutes per week, how last week compares, and a week-by-week list.
- **Your running** shows your typical pace, whether recent runs are
  faster or slower than usual, and every run with its pace, including
  runs that were left out and why.
- The home screen groups these into tiles: Baselines, Trends,
  Workouts, Running, and Synced data.
- The phone tells the server its timezone automatically, so "a day"
  always means your local day.

**What data we collect** (all from Apple Health)

| Data | How it's stored |
|---|---|
| Steps, walking + running distance, exercise minutes | One total per day |
| Sleep | One total per night (actual sleep only, not just "in bed") |
| Heart rate, resting heart rate, HRV, VO₂ max | Each individual reading |
| Workouts | Each session: type, time, duration, distance, avg heart rate |

**Behind the scenes, the server:**
- Never stores the same reading twice, even if the phone syncs it again.
- Updates daily totals as the day goes on. Today's step count is
  replaced by the newer total instead of being duplicated or going stale.
- Rejects impossible values (e.g. a resting heart rate of 400) without
  failing the rest of the sync.
- Handles time zones correctly. A "day" means *your* local day, and a
  sleep "night" runs from noon to noon so it isn't split at midnight.
- Keeps every user's data completely separate. No one can see anyone
  else's data, and automated tests check this.
- Keeps a record of every sync: what arrived, what was new, what was a
  duplicate, and what was rejected.

## Personal baselines (Milestone 3, part 1)

A baseline is **your** normal, not a population average. For each metric
it's the middle value of your last 28 complete days. Today doesn't count
because it isn't over. The "typical range" is the middle half of your
days. The exact rules are in
[`ANALYTICS_METHODOLOGY.md`](ANALYTICS_METHODOLOGY.md).

The app is honest about how much data it has:

| Days with data (of last 28) | What you see |
|---|---|
| fewer than 14 | "Not enough data yet", with no number shown |
| 14–20 | Baseline, **moderate** confidence |
| 21–28 | Baseline, **high** confidence |

Sample output (made-up values for illustration, not real health data):

| Metric | Baseline | Typical range | Confidence |
|---|---|---|---|
| Resting heart rate | 60 bpm | 57–64 | Moderate (16 days) |
| HRV | 45 ms | 40–52 | Moderate (18 days) |
| Steps | ~8,000 / day | ~6,500–9,500 | High (28 days) |
| Sleep | — | — | Not enough data (9 nights; needs 14) |

## Trends (Milestone 3, part 2)

A trend compares **your last 7 complete days** with **your normal from
the 4 weeks before that**. The two periods never overlap, so a real
change can't hide by becoming part of its own "normal". If the last
week's middle value is outside your typical range, it's shown as
"above" or "below". Otherwise it's "in line". It's described neutrally
and never labelled good or bad.

It needs at least 4 days of data in the last week and 14 days in the 4
weeks before. Otherwise it says which part is missing.

Sample output (made-up values for illustration, not real health data):

| Metric | Trend |
|---|---|
| Steps | **Above your typical range**: ~10,000/day last week vs. a normal of ~8,000 (+25%) |
| Resting heart rate | Not enough history yet (12 of the 14 days needed before last week) |
| Sleep | Not enough data |

## Workouts (Milestone 3, part 3)

The app tracks two things per week: **how many workouts** and **how many
minutes**. Minutes works for every type, including strength. Weeks are
the 7-day blocks ending yesterday.

**A week only counts if your watch was worn at least 4 days.** Without
this, the weeks before you started wearing your watch would look like
weeks with zero workouts and drag your "normal" down. Untracked weeks
are shown but not counted.

Sample output (made-up values for illustration, not real health data):

| | Your normal (last 4 weeks) | Last week |
|---|---|---|
| Workouts per week | 3 (typical 2–4), moderate confidence | 4: 2 runs, 1 walk, 1 strength |
| Workout time per week | ~2 h (typical ~1.5–2.5 h), moderate confidence | ~2 h |

If the same session is saved twice by two apps, it's counted once (see
"Running" below).

## Running (Milestone 3, part 4)

**Pace** is time per kilometre, so lower is faster. Your typical pace
is the middle value of your runs in the last 4 weeks. Runs under 1 km,
runs without distance, and runs with an impossible pace (likely
recording errors) are listed but left out of the numbers.

**Duplicate recordings:** two apps can save the same session. For
example, a 60-minute "run" (11:32/km) that completely contains a
30-minute run (6:00/km) of about the same distance is one run, recorded
twice. The app spots this automatically: when two workouts of the
same type overlap, it keeps the faster-moving record (the other one
included time standing still) and shows the other as a duplicate.
Nothing is deleted.

Sample output (made-up values for illustration, not real health data):

| | |
|---|---|
| Your typical pace | **6:00 /km** (typical 5:52–6:15), moderate confidence from 3 runs |
| Your runs | 6:30/km · 5:45/km · 6:00/km (+ one duplicate, left out) |
| Faster or slower lately? | Not yet: there are no runs in the 4 weeks before the last 2 weeks to compare with |

## Proof it works

- **Real iPhone 17 test (8 Dec 2026):** full sync with Apple Watch data.
  Every data type arrived with zero errors: heart rate, resting heart
  rate, HRV, steps, distance, exercise minutes, sleep, VO₂ max, and
  workouts.
- **Earlier test (17 Nov 2026)** on the same phone, before it had Watch
  history: steps, distance, and heart rate worked.
- **146 automated backend tests pass.** They cover login and security,
  duplicate handling, bad data, time zones, data separation between
  users, and every baseline rule: the coverage thresholds, today being
  left out, one odd day not skewing the result, data from two sources
  never being mixed, late-arriving data, and local-day grouping. Trend
  tests check that the two periods never overlap, the above/below/in-line
  boundaries, that one odd day doesn't flip a trend, and each
  "not enough data" case. Workout tests check that untracked weeks are
  left out rather than counted as zero, that a tracked week with no
  workouts *is* a real zero, the 4-day and 3-week thresholds, local-day
  week assignment, and that workouts from two platforms are never
  double-counted. Running tests check the pace formula, each reason a
  run can be left out, faster/slower labels, the confidence thresholds,
  and duplicate detection, including one record fully containing another.
- **Timezone fix confirmed on the phone:** the profile now follows the
  device timezone. Mobile time zone logic has its own tests, run in two time zones.

## Open questions and known limitations

- **Sleep needs enough tracked nights.** The sleep baseline appears only
  once 14 nights have been tracked within a 28-day window.
- **Runs of every length are pooled.** A long easy run and a short fast
  one both count toward the same typical pace.
- **We don't know which app recorded a workout.** That's why duplicates
  are resolved by speed. Recording the app name in future syncs would
  make this more reliable.
- Recommendations come in Milestones 4–5.
- **Workouts need a watch.** A week only counts if heart-rate data shows
  the watch was worn, so workouts logged on the phone alone don't build
  a baseline.
- **Travel across timezones:** heart rate and HRV readings are grouped
  into days using your *current* timezone. A trip abroad could shift a
  few readings onto a neighbouring day. This is acceptable for now.
- **Developer builds only.** The app is installed straight from a Mac
  with a free Apple developer account, so it **expires every 7 days**
  and needs reinstalling. It isn't on TestFlight or the App Store.
- **Runs locally only.** The server and database run on the development
  Mac, so the phone must be on the same Wi-Fi. No cloud hosting yet.
- **The local database contains real personal health data** from the
  test iPhone, alongside synthetic demo accounts. Keep it out of demo
  data, test files, and anything shared.

## Decisions still to make

- **Which AI provider and model** to use for coaching (needed by
  Milestone 4).
- **How long to keep health data** (needed before any real deployment).
- **Where to host** the server (local only for now, through at least
  Milestone 5).

## Key decisions already made

- **Simple architecture:** one backend application, not many small
  services, because it's faster to build and enough for this scale.
- **Numbers come from formulas, never from the AI.** Every figure a user
  sees is calculated by documented, testable code. The AI will only
  explain those numbers, never invent or compute them.
- **Rules before machine learning.** Recommendations will come from
  clear rules that get refined based on what actually happened, not from
  a trained model.
- **No medical claims, and no claims of cause.** We'll say "your resting
  heart rate went down after you followed this," never "this caused it."
- **Existing Apple Health library instead of custom native code.** The
  first library we picked stopped working with the current React Native
  version, so we switched to an actively maintained one rather than
  writing and maintaining our own native code.

## What's next

**Milestone 3 is fully built and tested.** It's marked done once you've
looked over the new screens on the phone and they match the numbers
above:
1. ✅ Personal baselines for resting heart rate, HRV, sleep, and steps.
2. ✅ Trends: last 7 days compared with your normal.
3. ✅ Workouts: how often and how long, per week.
4. ✅ Running: typical pace, faster/slower lately, and duplicate
   detection.

**Then Milestone 4: AI coaching.** The AI coach will explain these
numbers (it never calculates its own) and generate conservative,
explainable recommendations. One decision is needed first: **which AI
provider and model to use.**
