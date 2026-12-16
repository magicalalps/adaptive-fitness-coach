/**
 * Pure date-bucketing / unit-conversion helpers for the HealthKit
 * integration. Deliberately free of React Native imports so it can be
 * unit-tested under plain Node with different TZ values
 * (see tests/healthKitBucketing.test.ts).
 *
 * "Day" and "night" boundaries are computed in the DEVICE's local
 * timezone (docs/DATA_DICTIONARY.md §4: day boundaries are local, not
 * UTC). Timestamps sent to the backend are still absolute instants
 * (ISO 8601 with Z) — only the bucket a value belongs to is local.
 */
import type { MeasurementIn, MetricType } from "../types/ingestion";

/**
 * HKCategoryValueSleepAnalysis raw values counted as asleep:
 * asleepUnspecified=1, asleepCore=3, asleepDeep=4, asleepREM=5.
 * inBed=0 and awake=2 (and anything unrecognised) are excluded.
 */
export const ASLEEP_SLEEP_VALUES: ReadonlySet<number> = new Set([1, 3, 4, 5]);

export interface TimedValue {
  value: number;
  startDate: string; // ISO 8601
}

export interface SleepInterval {
  value: number; // HKCategoryValueSleepAnalysis raw value
  startDate: string;
  endDate: string;
}

/** YYYY-MM-DD of the given instant in the device's local timezone. */
export function localDateKey(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/** Local midnight at the start of the local day containing `d`. */
export function localDayStart(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

function parseDateKey(key: string): [number, number, number] {
  const [y, m, d] = key.split("-").map(Number);
  return [y, m - 1, d];
}

/**
 * Widen a query range so it starts at local midnight. Daily aggregates
 * update-on-resync on the backend, so querying from mid-day (e.g. an
 * incremental sync since last_successful_sync_at) would otherwise
 * overwrite a full day's stored total with a partial one.
 */
export function expandToLocalDayStart(range: { startDate: string; endDate: string }) {
  return {
    startDate: localDayStart(new Date(range.startDate)).toISOString(),
    endDate: range.endDate,
  };
}

/**
 * Sum statistics buckets into one measurement per local calendar day,
 * keyed `${metric}:${YYYY-MM-DD}`. The caller requests calendar-day
 * buckets (`{ day: 1 }`, so 23h/25h DST days are handled by HealthKit);
 * grouping by the bucket's local start date here keeps the result
 * correct even if finer-grained (e.g. hourly) buckets are passed in.
 */
export function sumIntoLocalDays(
  buckets: TimedValue[],
  metric_type: MetricType,
  unit: string
): MeasurementIn[] {
  const totals = new Map<string, number>();
  for (const b of buckets) {
    const key = localDateKey(new Date(b.startDate));
    totals.set(key, (totals.get(key) ?? 0) + b.value);
  }
  return Array.from(totals.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([day, total]) => ({
      metric_type,
      value: total,
      unit,
      source_platform: "apple_healthkit",
      measured_at: new Date(...parseDateKey(day)).toISOString(),
      original_source_id: `${metric_type}:${day}`,
      measurement_type: "measured",
    }));
}

/**
 * The "night" a moment belongs to: local noon-to-noon window, keyed by
 * the date of the evening it starts on. 23:30 Nov 12 and 06:00 Nov 13
 * both belong to night "2026-11-12".
 */
export function sleepNightKey(d: Date): string {
  if (d.getHours() >= 12) return localDateKey(d);
  return localDateKey(new Date(d.getFullYear(), d.getMonth(), d.getDate() - 1));
}

/** Local noon starting the night window for `key`. */
export function sleepNightStart(key: string): Date {
  const [y, m, d] = parseDateKey(key);
  return new Date(y, m, d, 12);
}

/** Widen a range to start at the beginning of its first sleep-night window. */
export function expandToSleepNightStart(range: { startDate: string; endDate: string }) {
  return {
    startDate: sleepNightStart(sleepNightKey(new Date(range.startDate))).toISOString(),
    endDate: range.endDate,
  };
}

/**
 * One sleep_duration measurement per night. Asleep intervals are
 * unioned before summing, so the same sleep recorded by two sources
 * (e.g. iPhone + Apple Watch) is counted once, not twice.
 */
export function sleepDurationByNight(samples: SleepInterval[]): MeasurementIn[] {
  const byNight = new Map<string, Array<[number, number]>>();
  for (const s of samples) {
    if (!ASLEEP_SLEEP_VALUES.has(s.value)) continue;
    const start = new Date(s.startDate).getTime();
    const end = new Date(s.endDate).getTime();
    if (!(end > start)) continue;
    const key = sleepNightKey(new Date(start));
    const list = byNight.get(key) ?? [];
    list.push([start, end]);
    byNight.set(key, list);
  }

  return Array.from(byNight.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([night, intervals]) => {
      intervals.sort((a, b) => a[0] - b[0]);
      let totalMs = 0;
      let [curStart, curEnd] = intervals[0];
      for (const [s, e] of intervals.slice(1)) {
        if (s <= curEnd) {
          curEnd = Math.max(curEnd, e);
        } else {
          totalMs += curEnd - curStart;
          [curStart, curEnd] = [s, e];
        }
      }
      totalMs += curEnd - curStart;

      return {
        metric_type: "sleep_duration" as const,
        value: Math.round(totalMs / 60000),
        unit: "minute",
        source_platform: "apple_healthkit" as const,
        measured_at: sleepNightStart(night).toISOString(),
        original_source_id: `sleep_duration:${night}`,
        measurement_type: "estimated" as const,
      };
    });
}
