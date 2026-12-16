import { useCallback, useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";

import { getRunningAnalytics } from "../services/analyticsService";
import type { RunEntry, RunningAnalyticsResponse } from "../types/analytics";
import { formatDuration, formatPace, formatValue } from "../utils/healthDataFormat";

// Neutral, descriptive wording only.
const DIRECTION_TEXT = {
  faster: "Faster than your typical pace",
  slower: "Slower than your typical pace",
  in_line: "In line with your typical pace",
} as const;

const EXCLUDED_TEXT: Record<NonNullable<RunEntry["excluded_reason"]>, string> = {
  duplicate: "Same run recorded twice. Counted once, using the other record.",
  no_distance: "No distance recorded",
  too_short: "Shorter than 1 km",
  implausible_pace: "Pace outside 2:30–15:00 /km, likely a recording error",
};

function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function formatDay(iso: string): string {
  return parseDay(iso).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}

function shortDay(iso: string): string {
  return parseDay(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function RunRow({ run }: { run: RunEntry }) {
  return (
    <View style={[styles.runRow, !run.included && styles.runExcluded]}>
      <View style={{ flex: 1 }}>
        <Text style={styles.runDate}>{formatDay(run.date)}</Text>
        <Text style={styles.meta}>
          {run.distance_meters != null ? formatValue(run.distance_meters, "meter") : "—"} ·{" "}
          {formatDuration(run.duration_seconds)}
          {run.average_heart_rate_bpm != null ? ` · avg ${Math.round(run.average_heart_rate_bpm)} bpm` : ""}
        </Text>
        {run.excluded_reason && <Text style={styles.excludedNote}>{EXCLUDED_TEXT[run.excluded_reason]}</Text>}
      </View>
      <Text style={[styles.runPace, !run.included && styles.runPaceExcluded]}>
        {run.pace_s_per_km != null ? formatPace(run.pace_s_per_km) : "—"}
      </Text>
    </View>
  );
}

export default function RunningScreen() {
  const [data, setData] = useState<RunningAnalyticsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await getRunningAnalytics());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't load running analytics.");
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

  const b = data?.baseline_stats;
  const runsWord = (n: number) => `${n} run${n === 1 ? "" : "s"}`;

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
        Pace is time per kilometre, so a lower number means faster. Runs of different lengths are
        compared as they are, which means a long easy run and a short fast one both count.
      </Text>
      {error && <Text style={styles.error}>{error}</Text>}

      {data && (
        <View style={styles.card}>
          <View style={styles.cardHeader}>
            <Text style={styles.metricName}>Your running pace</Text>
            {data.confidence && (
              <Text style={[styles.badge, data.confidence === "high" ? styles.badgeHigh : styles.badgeModerate]}>
                {data.confidence} confidence
              </Text>
            )}
          </View>

          {b ? (
            <>
              <Text style={styles.value}>{formatPace(b.median)}</Text>
              <Text style={styles.meta}>
                Typical {formatPace(b.p25)} – {formatPace(b.p75)} · from {runsWord(data.baseline_runs)} in
                the last 4 weeks
                {data.baseline_median_distance_m != null
                  ? ` · usual run ${formatValue(data.baseline_median_distance_m, "meter")}`
                  : ""}
              </Text>
            </>
          ) : (
            <>
              <Text style={styles.insufficient}>Not enough runs yet</Text>
              <Text style={styles.meta}>
                Needs {runsWord(data.min_runs_for_baseline)} in the last 4 weeks (you have{" "}
                {data.baseline_runs}).
              </Text>
            </>
          )}

          <View style={styles.divider} />

          {data.direction ? (
            <>
              <Text style={[styles.trend, data.direction !== "in_line" && styles.trendOutside]}>
                {DIRECTION_TEXT[data.direction]}
              </Text>
              <Text style={styles.meta}>
                Last 2 weeks: {formatPace(data.recent_median_pace!)} vs.{" "}
                {formatPace(data.reference_stats!.median)} in the 4 weeks before
              </Text>
            </>
          ) : (
            <>
              <Text style={styles.trendMuted}>No pace trend yet</Text>
              <Text style={styles.meta}>
                {data.recent_median_pace != null
                  ? `Last 2 weeks: ${formatPace(data.recent_median_pace)}. `
                  : `Needs ${runsWord(data.min_recent_runs)} in the last 2 weeks (you have ${data.recent_runs}). `}
                {data.trend_insufficient_reason === "reference" || data.trend_insufficient_reason === "both"
                  ? `Needs ${runsWord(data.min_reference_runs)} in the 4 weeks before (${shortDay(
                      data.reference_start
                    )} – ${shortDay(data.reference_end)}) to compare against (you have ${data.reference_runs}).`
                  : ""}
              </Text>
            </>
          )}
        </View>
      )}

      {data && (
        <>
          <Text style={styles.sectionTitle}>Runs (last 8 weeks)</Text>
          {data.runs.length === 0 ? (
            <Text style={styles.meta}>No runs recorded.</Text>
          ) : (
            data.runs.map((r) => <RunRow key={r.id} run={r} />)
          )}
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
  value: { fontSize: 28, fontWeight: "600" },
  insufficient: { fontSize: 18, fontWeight: "600", color: "#888" },
  meta: { color: "#666", fontSize: 13 },
  divider: { height: StyleSheet.hairlineWidth, backgroundColor: "#ddd", marginVertical: 6 },
  trend: { fontSize: 15, fontWeight: "600" },
  trendOutside: { color: "#1565c0" },
  trendMuted: { fontSize: 15, fontWeight: "600", color: "#888" },
  sectionTitle: { fontSize: 16, fontWeight: "600", marginTop: 8 },
  runRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 10,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "#ddd",
  },
  runExcluded: { opacity: 0.6 },
  runDate: { fontWeight: "600" },
  runPace: { fontSize: 16, fontWeight: "600", marginLeft: 12 },
  runPaceExcluded: { textDecorationLine: "line-through" },
  excludedNote: { color: "#a15c00", fontSize: 12, marginTop: 2 },
  footer: { color: "#999", fontSize: 11, textAlign: "center", marginTop: 8 },
});
