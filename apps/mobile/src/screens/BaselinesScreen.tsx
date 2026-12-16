import { useCallback, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";

import { getBaselines } from "../services/analyticsService";
import type { Baseline, BaselinesResponse } from "../types/analytics";
import { METRIC_LABELS, formatValue } from "../utils/healthDataFormat";

function formatDay(isoDate: string): string {
  // YYYY-MM-DD is already the user's local day — format without shifting timezones.
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function dayWord(b: Baseline, n: number): string {
  const word = b.metric_type === "sleep_duration" ? "night" : "day";
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function BaselineCard({ b }: { b: Baseline }) {
  const [expanded, setExpanded] = useState(false);
  const label = METRIC_LABELS[b.metric_type] ?? b.metric_type;
  const progress = Math.min(1, b.days_with_data / b.window_days);

  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <Text style={styles.metricName}>{label}</Text>
        {b.confidence && (
          <Text style={[styles.badge, b.confidence === "high" ? styles.badgeHigh : styles.badgeModerate]}>
            {b.confidence} confidence
          </Text>
        )}
      </View>

      {b.stats ? (
        <>
          <Text style={styles.value}>{formatValue(b.stats.median, b.unit)}</Text>
          <Text style={styles.meta}>
            Typical range: {formatValue(b.stats.p25, b.unit)} – {formatValue(b.stats.p75, b.unit)}
          </Text>
        </>
      ) : (
        <>
          <Text style={styles.insufficient}>Not enough data yet</Text>
          <Text style={styles.meta}>
            Needs {dayWord(b, b.min_days_required)} out of the last {b.window_days}. You have{" "}
            {dayWord(b, b.days_with_data)}.
          </Text>
        </>
      )}

      <View style={styles.progressTrack}>
        <View style={[styles.progressFill, { width: `${progress * 100}%` }]} />
      </View>
      <Text style={styles.meta}>
        Based on {dayWord(b, b.days_with_data)} of the last {b.window_days} ({b.coverage_pct}%)
      </Text>

      {b.daily_values.length > 0 && (
        <Pressable onPress={() => setExpanded((e) => !e)} hitSlop={8}>
          <Text style={styles.link}>{expanded ? "Hide" : "Show"} the daily values used</Text>
        </Pressable>
      )}
      {expanded &&
        [...b.daily_values].reverse().map((d) => (
          <View key={d.date} style={styles.dailyRow}>
            <Text style={styles.dailyDate}>{formatDay(d.date)}</Text>
            <Text style={styles.dailyValue}>
              {formatValue(d.value, b.unit)}
              {d.sample_count > 1 ? <Text style={styles.meta}>  (median of {d.sample_count})</Text> : null}
            </Text>
          </View>
        ))}
    </View>
  );
}

export default function BaselinesScreen() {
  const [data, setData] = useState<BaselinesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await getBaselines());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't load baselines.");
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
        Your baseline is your personal normal: the middle value of your last 28 complete days. Today
        isn't included because it isn't over yet.
      </Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {data?.baselines.map((b) => <BaselineCard key={b.metric_type} b={b} />)}
      {data && (
        <Text style={styles.footer}>
          {formatDay(data.window_start)} – {formatDay(data.window_end)} · {data.timezone} ·{" "}
          {data.methodology_version}
        </Text>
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
  metricName: { fontWeight: "600" },
  badge: { fontSize: 11, fontWeight: "600", paddingHorizontal: 8, paddingVertical: 2, borderRadius: 10, overflow: "hidden" },
  badgeHigh: { backgroundColor: "#e3f2e6", color: "#2e7d32" },
  badgeModerate: { backgroundColor: "#fff4e0", color: "#a15c00" },
  value: { fontSize: 26, fontWeight: "600" },
  insufficient: { fontSize: 18, fontWeight: "600", color: "#888" },
  meta: { color: "#777", fontSize: 12 },
  progressTrack: { height: 4, backgroundColor: "#eee", borderRadius: 2, marginTop: 6 },
  progressFill: { height: 4, backgroundColor: "#111", borderRadius: 2 },
  link: { color: "#1565c0", fontSize: 13, marginTop: 6 },
  dailyRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 3 },
  dailyDate: { color: "#555", fontSize: 13 },
  dailyValue: { fontSize: 13, fontWeight: "500" },
  footer: { color: "#999", fontSize: 11, textAlign: "center", marginTop: 8 },
});
