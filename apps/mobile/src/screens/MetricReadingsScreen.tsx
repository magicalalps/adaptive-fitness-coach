import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { listMeasurements } from "../services/healthDataService";
import type { MeasurementRead } from "../types/healthData";
import type { MainStackParamList } from "../navigation/RootNavigator";
import { METRIC_LABELS, formatValue, formatWhen } from "../utils/healthDataFormat";

type Props = NativeStackScreenProps<MainStackParamList, "MetricReadings">;

const PAGE_SIZE = 50;

export default function MetricReadingsScreen({ navigation, route }: Props) {
  const { source, metric } = route.params;
  const [rows, setRows] = useState<MeasurementRead[]>([]);
  const [loading, setLoading] = useState(false);
  const [hasMore, setHasMore] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    navigation.setOptions({ title: METRIC_LABELS[metric] ?? metric });
  }, [navigation, metric]);

  const loadMore = useCallback(async () => {
    if (loading || !hasMore) return;
    setLoading(true);
    setError(null);
    try {
      const page = await listMeasurements(source, metric, PAGE_SIZE, rows.length);
      setRows((prev) => [...prev, ...page]);
      setHasMore(page.length === PAGE_SIZE);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't load readings.");
    } finally {
      setLoading(false);
    }
  }, [loading, hasMore, source, metric, rows.length]);

  useEffect(() => {
    loadMore();
    // first page only; later pages come from onEndReached
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <FlatList
      contentContainerStyle={styles.container}
      data={rows}
      keyExtractor={(r) => r.id}
      onEndReached={loadMore}
      onEndReachedThreshold={0.5}
      renderItem={({ item }) => (
        <View style={styles.row}>
          <View style={{ flex: 1 }}>
            <Text style={styles.when}>{formatWhen(item.metric_type, item.measured_at)}</Text>
            <Text style={styles.meta}>
              {item.source_device ?? "Unknown device"}
              {item.measurement_type !== "measured" ? ` · ${item.measurement_type}` : ""}
            </Text>
          </View>
          <Text style={styles.value}>{formatValue(item.value, item.unit)}</Text>
        </View>
      )}
      ListHeaderComponent={
        <Text style={styles.header}>Newest first. {error ? "" : "Scroll for older readings."}</Text>
      }
      ListEmptyComponent={!loading ? <Text style={styles.empty}>No readings.</Text> : undefined}
      ListFooterComponent={
        <>
          {loading && <ActivityIndicator style={{ marginVertical: 16 }} />}
          {error && <Text style={styles.error}>{error}</Text>}
          {!hasMore && rows.length > 0 && (
            <Text style={styles.end}>{rows.length.toLocaleString()} readings — that's all of them.</Text>
          )}
        </>
      }
    />
  );
}

const styles = StyleSheet.create({
  container: { padding: 16 },
  header: { color: "#777", fontSize: 12, marginBottom: 8 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 10,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: "#ddd",
  },
  when: { fontWeight: "500" },
  meta: { color: "#888", fontSize: 12, marginTop: 2 },
  value: { fontSize: 16, fontWeight: "600", marginLeft: 12 },
  empty: { color: "#888", marginTop: 16 },
  error: { color: "#c0392b", marginTop: 8 },
  end: { color: "#999", fontSize: 12, textAlign: "center", marginVertical: 16 },
});
