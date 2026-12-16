/// <reference types="node" />
/**
 * Unit tests for the pure HealthKit bucketing helpers. Synthetic data only.
 *
 * Timezone-dependent cases only run under the TZ they're written for;
 * `npm test` runs this file once per TZ (see package.json).
 *   TZ=America/New_York  — DST transitions (2026-03-08 spring forward,
 *                          2026-11-01 fall back)
 *   TZ=Asia/Kolkata      — UTC+05:30, where UTC-date bucketing would
 *                          split every night at 05:30 local
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import {
  expandToLocalDayStart,
  expandToSleepNightStart,
  localDateKey,
  sleepDurationByNight,
  sumIntoLocalDays,
  type TimedValue,
} from "../src/integrations/healthKitBucketing.ts";

const TZ = process.env.TZ;
const onlyIn = (tz: string) => ({ skip: TZ !== tz ? `requires TZ=${tz}` : false });

/** Hourly buckets of `value` each, starting at local midnight of y-m-d, for `hours` hours. */
function hourlyBuckets(y: number, m: number, d: number, hours: number, value: number): TimedValue[] {
  const start = new Date(y, m - 1, d).getTime();
  return Array.from({ length: hours }, (_, i) => ({
    value,
    startDate: new Date(start + i * 3_600_000).toISOString(),
  }));
}

test("daily sums: stable per-day keys, measured_at is local midnight", () => {
  const out = sumIntoLocalDays(
    [...hourlyBuckets(2026, 6, 10, 24, 100), ...hourlyBuckets(2026, 6, 11, 24, 50)],
    "steps",
    "count"
  );
  assert.deepEqual(
    out.map((m) => [m.original_source_id, m.value]),
    [
      ["steps:2026-06-10", 2400],
      ["steps:2026-06-11", 1200],
    ]
  );
  assert.equal(out[0].measured_at, new Date(2026, 5, 10).toISOString());
  assert.equal(out[0].metric_type, "steps");
  assert.equal(out[0].unit, "count");
});

test("incremental range is widened back to local midnight", () => {
  const since = new Date(2026, 5, 10, 14, 37);
  const r = expandToLocalDayStart({ startDate: since.toISOString(), endDate: "x" });
  assert.equal(r.startDate, new Date(2026, 5, 10).toISOString());
  assert.equal(r.endDate, "x");
});

test("DST spring-forward day has 23 hourly buckets, all in one local day", onlyIn("America/New_York"), () => {
  const out = sumIntoLocalDays(hourlyBuckets(2026, 3, 8, 23, 10), "steps", "count");
  assert.deepEqual(out.map((m) => [m.original_source_id, m.value]), [["steps:2026-03-08", 230]]);
  // The 24th hour is already the next local day.
  assert.equal(localDateKey(new Date(new Date(2026, 2, 8).getTime() + 23 * 3_600_000)), "2026-03-09");
});

test("DST fall-back day has 25 hourly buckets, all in one local day", onlyIn("America/New_York"), () => {
  const out = sumIntoLocalDays(hourlyBuckets(2026, 11, 1, 25, 10), "steps", "count");
  assert.deepEqual(out.map((m) => [m.original_source_id, m.value]), [["steps:2026-11-01", 250]]);
});

test("Kolkata: buckets after 05:30 local stay on the local day (not split at UTC midnight)", onlyIn("Asia/Kolkata"), () => {
  const out = sumIntoLocalDays(hourlyBuckets(2026, 6, 10, 24, 1), "steps", "count");
  assert.deepEqual(out.map((m) => [m.original_source_id, m.value]), [["steps:2026-06-10", 24]]);
});

test("sleep: a night spanning midnight is one measurement keyed by the evening", () => {
  const out = sleepDurationByNight([
    { value: 3, startDate: new Date(2026, 5, 10, 23, 0).toISOString(), endDate: new Date(2026, 5, 11, 1, 0).toISOString() },
    { value: 4, startDate: new Date(2026, 5, 11, 1, 0).toISOString(), endDate: new Date(2026, 5, 11, 2, 0).toISOString() },
    { value: 2, startDate: new Date(2026, 5, 11, 2, 0).toISOString(), endDate: new Date(2026, 5, 11, 2, 15).toISOString() },
    { value: 5, startDate: new Date(2026, 5, 11, 2, 15).toISOString(), endDate: new Date(2026, 5, 11, 6, 15).toISOString() },
  ]);
  assert.equal(out.length, 1);
  assert.equal(out[0].original_source_id, "sleep_duration:2026-06-10");
  assert.equal(out[0].value, 7 * 60); // 2h + 1h + 4h, the 15-min AWAKE excluded
  assert.equal(out[0].measured_at, new Date(2026, 5, 10, 12).toISOString());
});

test("sleep: overlapping intervals from two sources are counted once", () => {
  const night = (h1: number, h2: number, source: string) => ({
    value: source === "watch" ? 3 : 1,
    startDate: new Date(2026, 5, 10, h1).toISOString(),
    endDate: new Date(2026, 5, 10, h2).toISOString(),
  });
  // iPhone says 21:00-23:00 asleep, Watch says 22:00-23:30 core.
  const out = sleepDurationByNight([
    night(21, 23, "phone"),
    { ...night(22, 23, "watch"), endDate: new Date(2026, 5, 10, 23, 30).toISOString() },
  ]);
  assert.equal(out[0].value, 150); // union 21:00-23:30, not 120 + 90
});

test("sleep: inBed / awake / unrecognised values and zero-length intervals are ignored", () => {
  const t = (h: number) => new Date(2026, 5, 10, h).toISOString();
  assert.deepEqual(
    sleepDurationByNight([
      { value: 0, startDate: t(21), endDate: t(23) },
      { value: 99, startDate: t(21), endDate: t(23) },
      { value: 3, startDate: t(22), endDate: t(22) },
    ]),
    []
  );
});

test("sleep: incremental range is widened back to the start of its night window", () => {
  // A sync at 03:00 is mid-night: the window started at noon the previous day.
  const r = expandToSleepNightStart({ startDate: new Date(2026, 5, 11, 3).toISOString(), endDate: "x" });
  assert.equal(r.startDate, new Date(2026, 5, 10, 12).toISOString());
  const r2 = expandToSleepNightStart({ startDate: new Date(2026, 5, 11, 15).toISOString(), endDate: "x" });
  assert.equal(r2.startDate, new Date(2026, 5, 11, 12).toISOString());
});

test("Kolkata: a 23:00-07:00 night is NOT split at 05:30 local (UTC midnight)", onlyIn("Asia/Kolkata"), () => {
  const out = sleepDurationByNight([
    { value: 3, startDate: new Date(2026, 5, 10, 23).toISOString(), endDate: new Date(2026, 5, 11, 7).toISOString() },
    // A second interval that starts after 05:30 local (i.e. after UTC midnight).
    { value: 5, startDate: new Date(2026, 5, 11, 7).toISOString(), endDate: new Date(2026, 5, 11, 7, 30).toISOString() },
  ]);
  assert.deepEqual(out.map((m) => [m.original_source_id, m.value]), [["sleep_duration:2026-06-10", 510]]);
});

test("sleep across fall-back DST night is measured in real elapsed minutes", onlyIn("America/New_York"), () => {
  // 22:00 Oct 31 -> 06:00 Nov 1 local spans the repeated 01:00 hour: 9 real hours.
  const out = sleepDurationByNight([
    { value: 1, startDate: new Date(2026, 9, 31, 22).toISOString(), endDate: new Date(2026, 10, 1, 6).toISOString() },
  ]);
  assert.equal(out[0].original_source_id, "sleep_duration:2026-10-31");
  assert.equal(out[0].value, 9 * 60);
});
