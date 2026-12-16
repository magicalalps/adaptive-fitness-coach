import { useCallback, useState } from "react";
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";

import { getTrends } from "../services/analyticsService";
import type { Trend, TrendsResponse } from "../types/analytics";
import { METRIC_LABELS, formatValue } from "../utils/healthDataFormat";

// Neutral wording only: "above/below your typical range", never good/bad.
const DIRECTION_TEXT = {
  above: "Above your typical range",
  below: "Below your typical range",
  in_line: "In line with your normal",
} as const;

function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function formatDay(iso: string): string {
  return parseDay(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function dayKeys(start: string, end: string): string[] {
  const keys: string[] = [];
  const d = parseDay(start);
  const last = parseDay(end).getTime();
  while (d.getTime() <= last) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    keys.push(`${y}-${m}-${dd}`);
    d.setDate(d.getDate() + 1);
  }
  return keys;
}

const CHART_HEIGHT = 72;

/** 5-week bar strip: one slot per day (gaps for missing days), last 7 days darker,
 *  typical range shaded. */
function TrendChart({ trend, data }: { trend: Trend; data: TrendsResponse }) {
  const days = dayKeys(data.reference_start, data.recent_end);
  const byDay = new Map(trend.daily_values.map((d) => [d.date, d.value]));
  const values = trend.daily_values.map((d) => d.value);
  if (values.length === 0) return null;

  const band = trend.reference_stats;
  const all = band ? [...values, band.p25, band.p75] : values;
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const pad = (hi - lo) * 0.15 || Math.abs(hi) * 0.1 || 1;
  const yMin = Math.max(0, lo - pad);
  const yMax = hi + pad;
  const toPx = (v: number) => ((v - yMin) / (yMax - yMin)) * CHART_HEIGHT;

  return (
    <View>
      <View style={styles.chart}>
        {band && (
          <View
            style={[
              styles.band,
              { bottom: toPx(band.p25), height: Math.max(2, toPx(band.p75) - toPx(band.p25)) },
            ]}
          />
        )}
        {days.map((day) => {
          const v = byDay.get(day);
          const recent = day >= data.recent_start;
          return (
            <View key={day} style={styles.slot}>
              {v != null && (
                <View
                  style={[
                    styles.bar,
                    { height: Math.max(2, toPx(v)) },
                    recent ? styles.barRecent : styles.barReference,
                  ]}
                />
              )}
            </View>
          );
        })}
      </View>
      <View style={styles.chartLabels}>
        <Text style={styles.chartLabel}>{formatDay(data.reference_start)}</Text>
        <Text style={styles.chartLabel}>last 7 days →</Text>
      </View>
    </View>
  );
}

function insufficientText(t: Trend): string {
  const night = t.metric_type === "sleep_duration";
  const unit = (n: number) => `${n} ${night ? "night" : "day"}${n === 1 ? "" : "s"}`;
  const parts: string[] = [];
  if (t.insufficient_reason === "recent" || t.insufficient_reason === "both") {
    parts.push(`Needs ${unit(t.min_recent_days)} in the last week (you have ${t.recent_days_with_data}).`);
  }
  if (t.insufficient_reason === "reference" || t.insufficient_reason === "both") {
    parts.push(
      `Needs ${unit(t.min_reference_days)} in the 4 weeks before that to know your normal (you have ${t.reference_days_with_data}).`
    );
  }
  return parts.join(" ");
}

function TrendCard({ trend: t, data }: { trend: Trend; data: TrendsResponse }) {
  const label = METRIC_LABELS[t.metric_type] ?? t.metric_type;
  const ref = t.reference_stats;
  const sign = t.change != null && t.change > 0 ? "+" : "";

  return (
    <View style={styles.card}>
      <Text style={styles.metricName}>{label}</Text>
      {t.direction ? (
        <Text style={[styles.headline, t.direction !== "in_line" && styles.headlineOutside]}>
          {DIRECTION_TEXT[t.direction]}
        </Text>
      ) : (
        <Text style={styles.insufficient}>Not enough data for a trend yet</Text>
      )}

      {t.recent_median != null && (
        <Text style={styles.meta}>
          Last 7 days (median): <Text style={styles.strong}>{formatValue(t.recent_median, t.unit)}</Text>
        </Text>
      )}
      {ref && (
        <Text style={styles.meta}>
          Your normal: {formatValue(ref.median, t.unit)} (typical {formatValue(ref.p25, t.unit)} –{" "}
          {formatValue(ref.p75, t.unit)})
        </Text>
      )}
      {t.change_pct != null && (
        <Text style={styles.meta}>
          Change: {sign}
          {t.change_pct}%
        </Text>
      )}
      {t.status === "insufficient_data" && <Text style={styles.meta}>{insufficientText(t)}</Text>}

      <TrendChart trend={t} data={data} />
    </View>
  );
}

export default function TrendsScreen() {
  const [data, setData] = useState<TrendsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await getTrends());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't load trends.");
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
        Compares your last 7 complete days with your normal from the 4 weeks before. The shaded
        band is your typical range; darker bars are the last 7 days.
      </Text>
      {error && <Text style={styles.error}>{error}</Text>}
      {data?.trends.map((t) => <TrendCard key={t.metric_type} trend={t} data={data} />)}
      {data && (
        <Text style={styles.footer}>
          Last 7 days: {formatDay(data.recent_start)} – {formatDay(data.recent_end)} · Normal:{" "}
          {formatDay(data.reference_start)} – {formatDay(data.reference_end)} · {data.methodology_version}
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
  metricName: { fontWeight: "600", color: "#555" },
  headline: { fontSize: 18, fontWeight: "600" },
  headlineOutside: { color: "#1565c0" },
  insufficient: { fontSize: 16, fontWeight: "600", color: "#888" },
  meta: { color: "#666", fontSize: 13 },
  strong: { fontWeight: "600", color: "#222" },
  chart: {
    height: CHART_HEIGHT,
    flexDirection: "row",
    alignItems: "flex-end",
    marginTop: 10,
    gap: 1,
  },
  band: { position: "absolute", left: 0, right: 0, backgroundColor: "#e3eefc" },
  slot: { flex: 1, height: "100%", justifyContent: "flex-end" },
  bar: { width: "100%", borderTopLeftRadius: 1, borderTopRightRadius: 1 },
  barReference: { backgroundColor: "#b0b0b0" },
  barRecent: { backgroundColor: "#111" },
  chartLabels: { flexDirection: "row", justifyContent: "space-between", marginTop: 2 },
  chartLabel: { color: "#999", fontSize: 10 },
  footer: { color: "#999", fontSize: 11, textAlign: "center", marginTop: 8 },
});
