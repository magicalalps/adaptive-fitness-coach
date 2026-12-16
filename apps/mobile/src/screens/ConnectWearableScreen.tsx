import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import * as healthKit from "../integrations/healthKit";
import { connect } from "../services/wearableConnectionsService";
import { syncAppleHealthKit } from "../services/syncService";
import type { MainStackParamList } from "../navigation/RootNavigator";

type Props = NativeStackScreenProps<MainStackParamList, "ConnectWearable">;

const GRANTED_SCOPES = [
  "steps",
  "distance",
  "active_minutes",
  "resting_heart_rate",
  "heart_rate",
  "hrv",
  "vo2_max",
  "sleep_duration",
  "workouts",
];

const BACKFILL_DAYS = 30;

type Stage = "idle" | "requesting-permission" | "syncing" | "done" | "error";

export default function ConnectWearableScreen({ navigation }: Props) {
  const [stage, setStage] = useState<Stage>("idle");
  const [error, setError] = useState<string | null>(null);
  const [summaryText, setSummaryText] = useState<string | null>(null);

  const handleConnect = async () => {
    setError(null);
    setStage("requesting-permission");

    try {
      const available = await healthKit.isHealthKitAvailable();
      if (!available) {
        throw new Error("Health data isn't available on this device.");
      }

      await healthKit.requestAuthorization();
      const connection = await connect("apple_healthkit", GRANTED_SCOPES);

      setStage("syncing");
      const since = new Date();
      since.setDate(since.getDate() - BACKFILL_DAYS);
      const summary = await syncAppleHealthKit(connection.id, "backfill", since);

      const partial =
        summary.readErrors.length > 0
          ? ` Some data couldn't be read: ${summary.readErrors.join("; ")}`
          : "";
      setSummaryText(
        `Synced ${summary.measurementsAccepted} measurements and ${summary.workoutsAccepted} workouts from the last ${BACKFILL_DAYS} days.${partial}`
      );
      setStage("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong connecting to Health.");
      setStage("error");
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Connect Apple Health</Text>
      <Text style={styles.body}>
        We'll ask for permission to read your activity, heart rate, sleep, and workout data.
        Adaptive Fitness Coach never writes anything back to Health.
      </Text>

      {stage === "requesting-permission" && (
        <View style={styles.statusRow}>
          <ActivityIndicator />
          <Text style={styles.statusText}>Requesting permission...</Text>
        </View>
      )}
      {stage === "syncing" && (
        <View style={styles.statusRow}>
          <ActivityIndicator />
          <Text style={styles.statusText}>Syncing your last {BACKFILL_DAYS} days...</Text>
        </View>
      )}
      {stage === "done" && summaryText && <Text style={styles.success}>{summaryText}</Text>}
      {error && <Text style={styles.error}>{error}</Text>}

      {stage !== "done" ? (
        <Pressable
          style={styles.button}
          onPress={handleConnect}
          disabled={stage === "requesting-permission" || stage === "syncing"}
        >
          <Text style={styles.buttonText}>Connect</Text>
        </Pressable>
      ) : (
        <Pressable style={styles.button} onPress={() => navigation.replace("Home")}>
          <Text style={styles.buttonText}>Done</Text>
        </Pressable>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", padding: 24, gap: 16 },
  title: { fontSize: 24, fontWeight: "600" },
  body: { color: "#555", lineHeight: 20 },
  statusRow: { flexDirection: "row", alignItems: "center", gap: 10 },
  statusText: { color: "#555" },
  success: { color: "#1e7e34" },
  error: { color: "#c0392b" },
  button: {
    backgroundColor: "#111",
    borderRadius: 8,
    padding: 14,
    alignItems: "center",
    marginTop: 8,
  },
  buttonText: { color: "#fff", fontSize: 16, fontWeight: "600" },
});
