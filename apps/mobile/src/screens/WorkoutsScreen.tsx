import { useCallback, useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";

import { getWorkoutAnalytics } from "../services/analyticsService";
import type { WeekSummary, WorkoutAnalyticsResponse, WorkoutMeasure } from "../types/analytics";
import { formatValue } from "../utils/healthDataFormat";

const MEASURE_LABELS = {
  workouts_per_week: "Workouts per week",
  minutes_per_week: "Workout time per week",
} as const;

// Neutral wording only — never good/bad.
const DIRECTION_TEXT = {
  above: "Last week was above your typical range",
  below: "Last week was below your typical range",
  in_line: "Last week was in line with your normal",
} as const;

function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function formatDay(iso: string): string {
  return parseDay(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function fmt(m: WorkoutMeasure, v: number): string {
  return m.measure === "workouts_per_week" ? `${Math.round(v * 10) / 10}` : formatValue(v, "minute");
}

function weekValue(m: WorkoutMeasure, w: WeekSummary): number {
  return m.measure === "workouts_per_week" ? w.workout_count : w.total_duration_minutes;
}

const CHART_HEIGHT = 64;

function WeeklyChart({ measure, weeks }: { measure: WorkoutMeasure; weeks: WeekSummary[] }) {
  const values = weeks.filter((w) => w.covered).map((w) => weekValue(measure, w));
  const band = measure.baseline_stats;
  const hi = Math.max(1, ...values, band?.p75 ?? 0) * 1.1;
  const toPx = (v: number) => (v / hi) * CHART_HEIGHT;

  return (
    <View>
      <View style={styles.chart}>
        {band && (
          <View
            style={[styles.band, { bottom: toPx(band.p25), height: Math.max(2, toPx(band.p75) - toPx(band.p25)) }]}
          />
        )}
        {weeks.map((w, i) => {
          const last = i === weeks.length - 1;
          return (
            <View key={w.week_start} style={styles.slot}>
              {w.covered ? (
                <View
                  style={[
                    styles.bar,
                    { height: Math.max(2, toPx(weekValue(measure, w))) },
                    last ? styles.barRecent : styles.barReference,
                  ]}
                />
              ) : (
                <View style={styles.untrackedBar} />
              )}
            </View>
          );
        })}
      </View>
      <View style={styles.chartLabels}>
        <Text style={styles.chartLabel}>{formatDay(weeks[0].week_start)}</Text>
        <Text style={styles.chartLabel}>last week →</Text>
      </View>
    </View>
  );
}

function MeasureCard({ m, data }: { m: WorkoutMeasure; data: WorkoutAnalyticsResponse }) {
  const b = m.baseline_stats;
  const sign = m.change != null && m.change > 0 ? "+" : "";
  const needed = data.min_covered_weeks;

  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <Text style={styles.metricName}>{MEASURE_LABELS[m.measure]}</Text>
        {m.confidence && (
          <Text style={[styles.badge, m.confidence === "high" ? styles.badgeHigh : styles.badgeModerate]}>
            {m.confidence} confidence
          </Text>
        )}
      </View>

      {b ? (
        <>
          <Text style={styles.value}>{fmt(m, b.median)}</Text>
          <Text style={styles.meta}>
            Your normal (last 4 weeks) · typical {fmt(m, b.p25)} – {fmt(m, b.p75)}
          </Text>
        </>
      ) : (
        <>
          <Text style={styles.insufficient}>Not enough data yet</Text>
          <Text style={styles.meta}>
            Needs {needed} of the last 4 weeks with your watch worn (you have {m.baseline_covered_weeks}).
          </Text>
        </>
      )}

      <View style={styles.divider} />

      {m.direction ? (
        <>
          <Text style={[styles.trend, m.direction !== "in_line" && styles.trendOutside]}>
            {DIRECTION_TEXT[m.direction]}
          </Text>
          <Text style={styles.meta}>
            Last week: {fmt(m, m.recent_value!)} vs. {fmt(m, m.reference_stats!.median)} in the 4 weeks before
            {m.change_pct != null ? ` (${sign}${m.change_pct}%)` : ""}
          </Text>
        </>
      ) : (
        <>
          <Text style={styles.trendMuted}>No trend yet</Text>
          <Text style={styles.meta}>
            {m.trend_insufficient_reason === "recent" || m.trend_insufficient_reason === "both"
              ? "Your watch wasn't worn enough last week to compare it. "
              : `Last week: ${fmt(m, m.recent_value ?? 0)}. `}
            {m.trend_insufficient_reason === "reference" || m.trend_insufficient_reason === "both"
              ? `Needs ${needed} tracked weeks before last week to compare against (you have ${m.reference_covered_weeks}).`
              : ""}
          </Text>
        </>
      )}

      <WeeklyChart measure={m} weeks={data.weeks} />
    </View>
  );
}

function WeekRow({ w }: { w: WeekSummary }) {
  const types = Object.entries(w.by_type)
    .sort((a, b) => b[1].count - a[1].count)
    .map(([type, t]) => `${t.count} ${type}`)
    .join(" · ");
  const dupCount = Object.keys(w.duplicates_excluded ?? {}).length;
  return (
    <View style={styles.weekRow}>
      <Text style={styles.weekDates}>
        {formatDay(w.week_start)} – {formatDay(w.week_end)}
      </Text>
      {w.covered ? (
        <>
          <Text style={styles.weekMain}>
            {w.workout_count} workout{w.workout_count === 1 ? "" : "s"}
            {w.workout_count > 0 ? ` · ${formatValue(w.total_duration_minutes, "minute")}` : ""}
            {w.total_distance_meters > 0 ? ` · ${formatValue(w.total_distance_meters, "meter")}` : ""}
          </Text>
          {types ? <Text style={styles.meta}>{types}</Text> : null}
          {dupCount > 0 ? (
            <Text style={styles.dupNote}>
              {dupCount} duplicate recording{dupCount === 1 ? "" : "s"} ignored (same session saved twice)
            </Text>
          ) : null}
        </>
      ) : (
        <Text style={styles.meta}>
          Watch worn {w.tracked_days} of 7 days. Not counted, since we can't tell a rest week from an
          untracked one.
          {w.workout_count > 0 ? ` (${w.workout_count} workout${w.workout_count === 1 ? "" : "s"} recorded)` : ""}
        </Text>
      )}
    </View>
  );
}

export default function WorkoutsScreen() {
  const [data, setData] = useState<WorkoutAnalyticsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await getWorkoutAnalytics());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't load workout analytics.");
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  if (!data && !error) {
    return (
      <View style={styles.center}>
        <ActivityIndicator />
      </View>
    );
  }

  return (
    <ScrollView
      contentContainerStyle={styles.container}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={async () => {
            setRefreshing(true);
            await load();
            setRefreshing(false);
          }}
        />
      }
    >
      <Text style={styles.intro}>
        Weeks are the 7-day blocks ending yesterday. A week only counts if your watch was worn at
        least {data?.min_tracked_days_per_week ?? 4} days, so untracked weeks don't look like rest weeks.
      </Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {data?.measures.map((m) => <MeasureCard key={m.measure} m={m} data={data} />)}

      {data && (
        <>
          <Text style={styles.sectionTitle}>Week by week</Text>
          {[...data.weeks].reverse().map((w) => (
            <WeekRow key={w.week_start} w={w} />
          ))}
          <Text style={styles.footer}>
            {data.timezone} · {data.methodology_version}
          </Text>
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, justifyContent: "center", alignItems: "center" },
  container: { padding: 20, gap: 12, paddingBottom: 40 },
  intro: { color: "#666", fontSize: 13 },
  error: { color: "#c0392b" },
  card: { borderWidth: 1, borderColor: "#eee", borderRadius: 8, padding: 14, gap: 4 },
  cardHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  metricName: { fontWeight: "600", color: "#555" },
  badge: { fontSize: 11, fontWeight: "600", paddingHorizontal: 8, paddingVertical: 2, borderRadius: 10, overflow: "hidden" },
  badgeHigh: { backgroundColor: "#e3f2e6", color: "#2e7d32" },
  badgeModerate: { backgroundColor: "#fff4e0", color: "#a15c00" },
  value: { fontSize: 26, fontWeight: "600" },
  insufficient: { fontSize: 18, fontWeight: "600", color: "#888" },
  meta: { color: "#666", fontSize: 13 },
  divider: { height: StyleSheet.hairlineWidth, backgroundColor: "#ddd", marginVertical: 6 },
  trend: { fontSize: 15, fontWeight: "600" },
  trendOutside: { color: "#1565c0" },
  trendMuted: { fontSize: 15, fontWeight: "600", color: "#888" },
  chart: { height: CHART_HEIGHT, flexDirection: "row", alignItems: "flex-end", marginTop: 10, gap: 4 },
  band: { position: "absolute", left: 0, right: 0, backgroundColor: "#e3eefc" },
  slot: { flex: 1, height: "100%", justifyContent: "flex-end" },
  bar: { width: "100%", borderTopLeftRadius: 2, borderTopRightRadius: 2 },
  barReference: { backgroundColor: "#b0b0b0" },
  barRecent: { backgroundColor: "#111" },
  untrackedBar: { width: "100%", height: 2, backgroundColor: "#ddd" },
  chartLabels: { flexDirection: "row", justifyContent: "space-between", marginTop: 2 },
  chartLabel: { color: "#999", fontSize: 10 },
  sectionTitle: { fontSize: 16, fontWeight: "600", marginTop: 8 },
  weekRow: { paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: "#ddd", gap: 2 },
  weekDates: { fontWeight: "600" },
  weekMain: { fontSize: 14 },
  dupNote: { color: "#a15c00", fontSize: 12 },
  footer: { color: "#999", fontSize: 11, textAlign: "center", marginTop: 8 },
});
