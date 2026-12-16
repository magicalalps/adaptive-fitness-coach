import { useCallback, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { getHealthDataSummary, listWorkouts } from "../services/healthDataService";
import type { HealthDataSummary, WorkoutRead } from "../types/healthData";
import type { MainStackParamList } from "../navigation/RootNavigator";
import {
  METRIC_LABELS,
  SOURCE_LABELS,
  formatDate,
  formatDateTime,
  formatDuration,
  formatValue,
  formatWhen,
} from "../utils/healthDataFormat";

type Props = NativeStackScreenProps<MainStackParamList, "SyncedData">;

const RECENT_WORKOUTS = 10;

export default function SyncedDataScreen({ navigation, route }: Props) {
  const { source } = route.params;
  const [summary, setSummary] = useState<HealthDataSummary | null>(null);
  const [workouts, setWorkouts] = useState<WorkoutRead[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [s, w] = await Promise.all([
        getHealthDataSummary(source),
        listWorkouts(source, RECENT_WORKOUTS),
      ]);
      setSummary(s);
      setWorkouts(w);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't load your data.");
    }
  }, [source]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  };

  if (!summary && !error) {
    return (
      <View style={styles.center}>
        <ActivityIndicator />
      </View>
    );
  }

  return (
    <ScrollView
      contentContainerStyle={styles.container}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
    >
      <Text style={styles.intro}>
        Everything below is exactly what was synced from {SOURCE_LABELS[source]} — stored values,
        no calculations.
      </Text>
      {error && <Text style={styles.error}>{error}</Text>}

      {summary && summary.metrics.length === 0 && summary.workout_count === 0 && (
        <Text style={styles.empty}>
          Nothing synced from {SOURCE_LABELS[source]} yet. Use “Sync now” on the home screen.
        </Text>
      )}

      {summary && summary.metrics.length > 0 && (
        <>
          <Text style={styles.sectionTitle}>Measurements</Text>
          {summary.metrics.map((m) => (
            <Pressable
              key={m.metric_type}
              style={styles.card}
              onPress={() => navigation.navigate("MetricReadings", { source, metric: m.metric_type })}
            >
              <View style={styles.cardRow}>
                <Text style={styles.metricName}>{METRIC_LABELS[m.metric_type] ?? m.metric_type}</Text>
                <Text style={styles.chevron}>›</Text>
              </View>
              <Text style={styles.latestValue}>{formatValue(m.latest_value, m.unit)}</Text>
              <Text style={styles.meta}>Latest: {formatWhen(m.metric_type, m.last_measured_at)}</Text>
              <Text style={styles.meta}>
                {m.record_count.toLocaleString()} record{m.record_count === 1 ? "" : "s"} ·{" "}
                {formatDate(m.first_measured_at)} – {formatDate(m.last_measured_at)}
              </Text>
              {m.latest_source_device && <Text style={styles.meta}>Device: {m.latest_source_device}</Text>}
            </Pressable>
          ))}
        </>
      )}

      {summary && summary.workout_count > 0 && (
        <>
          <Text style={styles.sectionTitle}>
            Workouts ({summary.workout_count}
            {summary.workout_count > RECENT_WORKOUTS ? `, latest ${RECENT_WORKOUTS} shown` : ""})
          </Text>
          {workouts.map((w) => (
            <View key={w.id} style={styles.card}>
              <Text style={styles.metricName}>{w.workout_type}</Text>
              <Text style={styles.meta}>{formatDateTime(w.start_at)}</Text>
              <Text style={styles.meta}>
                {formatDuration(w.duration_seconds)}
                {w.distance_meters != null ? ` · ${formatValue(w.distance_meters, "meter")}` : ""}
                {w.average_heart_rate_bpm != null ? ` · avg ${Math.round(w.average_heart_rate_bpm)} bpm` : ""}
              </Text>
            </View>
          ))}
        </>
      )}

      {summary && summary.metrics.some((m) => m.last_ingested_at) && (
        <Text style={styles.footer}>
          Last received by server:{" "}
          {formatDateTime(
            summary.metrics
              .map((m) => m.last_ingested_at ?? "")
              .sort()
              .at(-1) as string
          )}
        </Text>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, justifyContent: "center", alignItems: "center" },
  container: { padding: 20, gap: 10, paddingBottom: 40 },
  intro: { color: "#666", fontSize: 13 },
  error: { color: "#c0392b" },
  empty: { color: "#888", marginTop: 16 },
  sectionTitle: { fontSize: 16, fontWeight: "600", marginTop: 14 },
  card: { borderWidth: 1, borderColor: "#eee", borderRadius: 8, padding: 14, gap: 2 },
  cardRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  metricName: { fontWeight: "600", textTransform: "capitalize" },
  chevron: { color: "#aaa", fontSize: 20 },
  latestValue: { fontSize: 22, fontWeight: "600", marginVertical: 2 },
  meta: { color: "#777", fontSize: 12 },
  footer: { color: "#999", fontSize: 11, marginTop: 16, textAlign: "center" },
});
