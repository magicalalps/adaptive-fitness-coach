// Display-only formatting of stored values (unit conversion for readability).
// No analytics here — values are shown exactly as synced.
import type { MetricType, SourcePlatform } from "../types/ingestion";

export const SOURCE_LABELS: Record<SourcePlatform, string> = {
  apple_healthkit: "Apple Health",
  android_health_connect: "Health Connect",
};

export const METRIC_LABELS: Record<MetricType, string> = {
  steps: "Steps",
  distance: "Walking + running distance",
  active_minutes: "Exercise minutes",
  sleep_duration: "Sleep",
  resting_heart_rate: "Resting heart rate",
  heart_rate: "Heart rate",
  hrv: "Heart rate variability",
  vo2_max: "VO₂ max",
};

/** Metrics stored as one value per local day (or per night for sleep). */
const DAILY_METRICS = new Set<MetricType>(["steps", "distance", "active_minutes", "sleep_duration"]);

export function isDailyMetric(metric: MetricType): boolean {
  return DAILY_METRICS.has(metric);
}

function formatMinutes(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

export function formatValue(value: number, unit: string): string {
  switch (unit) {
    case "meter":
      return value >= 1000 ? `${(value / 1000).toFixed(2)} km` : `${Math.round(value)} m`;
    case "minute":
      return formatMinutes(value);
    case "count":
      return Math.round(value).toLocaleString();
    case "bpm":
      return `${Math.round(value)} bpm`;
    case "ms":
      return `${Math.round(value)} ms`;
    case "ml/kg/min":
      return `${value.toFixed(1)} mL/kg/min`;
    default:
      return `${value} ${unit}`;
  }
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Label for when a reading applies: a day/night for daily metrics, a moment otherwise. */
export function formatWhen(metric: MetricType, iso: string): string {
  if (metric === "sleep_duration") return `Night of ${formatDate(iso)}`;
  return isDailyMetric(metric) ? formatDate(iso) : formatDateTime(iso);
}

export function formatDuration(seconds: number): string {
  return formatMinutes(seconds / 60);
}

/** Pace in seconds per km → "6:00 /km". */
export function formatPace(secondsPerKm: number): string {
  const total = Math.round(secondsPerKm);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")} /km`;
}
