import { useCallback, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { useAuth } from "../context/AuthContext";
import * as healthKit from "../integrations/healthKit";
import { listGoals } from "../services/goalsService";
import { getMyProfile, syncProfileTimezone } from "../services/userService";
import { listConnections } from "../services/wearableConnectionsService";
import { syncAppleHealthKit } from "../services/syncService";
import type { FitnessGoal } from "../types/fitnessGoal";
import type { UserProfile } from "../types/user";
import type { WearableConnection } from "../types/ingestion";
import type { MainStackParamList } from "../navigation/RootNavigator";

type Props = NativeStackScreenProps<MainStackParamList, "Home">;

function formatFreshness(lastSyncedAt: string | null): string {
  if (!lastSyncedAt) return "Never synced";
  const minutesAgo = Math.round((Date.now() - new Date(lastSyncedAt).getTime()) / 60000);
  if (minutesAgo < 1) return "Synced just now";
  if (minutesAgo < 60) return `Synced ${minutesAgo}m ago`;
  const hoursAgo = Math.round(minutesAgo / 60);
  if (hoursAgo < 24) return `Synced ${hoursAgo}h ago`;
  return `Synced ${Math.round(hoursAgo / 24)}d ago`;
}

export default function HomeScreen({ navigation }: Props) {
  const { logout } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [goals, setGoals] = useState<FitnessGoal[]>([]);
  const [connection, setConnection] = useState<WearableConnection | null>(null);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [syncResult, setSyncResult] = useState<string | null>(null);

  const loadConnection = useCallback(() => {
    listConnections()
      .then((connections) => setConnection(connections.find((c) => c.status === "connected") ?? null))
      .catch(() => {});
  }, []);

  useFocusEffect(
    useCallback(() => {
      getMyProfile()
        .then(async (p) => {
          setProfile(p);
          setProfile(await syncProfileTimezone(p));
        })
        .catch(() => {});
      listGoals().then(setGoals).catch(() => {});
      loadConnection();
    }, [loadConnection])
  );

  const handleSyncNow = async () => {
    if (!connection) return;
    setSyncError(null);
    setSyncResult(null);
    setIsSyncing(true);
    try {
      // Permission can reset (e.g. after a reinstall) while the backend
      // connection still exists; iOS only prompts if it is undetermined.
      await healthKit.requestAuthorization();
      const since = connection.last_successful_sync_at
        ? new Date(connection.last_successful_sync_at)
        : new Date(Date.now() - 7 * 24 * 60 * 60 * 1000);
      const summary = await syncAppleHealthKit(connection.id, "incremental", since);
      setSyncResult(
        summary.measurementsAccepted + summary.workoutsAccepted > 0
          ? `Synced ${summary.measurementsAccepted} new measurements and ${summary.workoutsAccepted} new workouts.`
          : "Up to date — no new data since your last sync."
      );
      if (summary.readErrors.length > 0) {
        setSyncError(`Some data couldn't be read: ${summary.readErrors.join("; ")}`);
      }
      loadConnection();
    } catch (err) {
      setSyncError(err instanceof Error ? `Sync failed: ${err.message}` : "Sync failed. Try again.");
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.greeting}>
        {profile?.display_name ? `Hi, ${profile.display_name}` : "Welcome"}
      </Text>

      {connection ? (
        <View style={styles.connectionCard}>
          <View>
            <Text style={styles.connectionPlatform}>Apple Health connected</Text>
            <Text style={styles.connectionFreshness}>
              {formatFreshness(connection.last_successful_sync_at)}
            </Text>
          </View>
          <Pressable style={styles.syncButton} onPress={handleSyncNow} disabled={isSyncing}>
            {isSyncing ? <ActivityIndicator size="small" /> : <Text style={styles.syncButtonText}>Sync now</Text>}
          </Pressable>
        </View>
      ) : (
        <Pressable style={styles.connectCard} onPress={() => navigation.navigate("ConnectWearable")}>
          <Text style={styles.connectCardText}>Connect Apple Health to see your data here</Text>
        </Pressable>
      )}
      {connection && (
        <View style={styles.tileGrid}>
          {(
            [
              ["Your baselines", () => navigation.navigate("Baselines")],
              ["Your trends", () => navigation.navigate("Trends")],
              ["Your workouts", () => navigation.navigate("Workouts")],
              ["Your running", () => navigation.navigate("Running")],
              ["Synced data", () => navigation.navigate("SyncedData", { source: "apple_healthkit" })],
            ] as const
          ).map(([label, onPress]) => (
            <Pressable key={label} style={styles.tile} onPress={onPress}>
              <Text style={styles.viewDataText}>{label}</Text>
            </Pressable>
          ))}
        </View>
      )}
      {syncResult && <Text style={styles.syncResult}>{syncResult}</Text>}
      {syncError && <Text style={styles.error}>{syncError}</Text>}

      <Text style={styles.sectionTitle}>Your goals</Text>
      <FlatList
        data={goals}
        keyExtractor={(goal) => goal.id}
        renderItem={({ item }) => (
          <View style={styles.goalCard}>
            <Text style={styles.goalType}>{item.goal_type.replaceAll("_", " ")}</Text>
            {item.description && <Text style={styles.goalDescription}>{item.description}</Text>}
          </View>
        )}
        ListEmptyComponent={<Text style={styles.empty}>No goals yet.</Text>}
      />

      <Pressable style={styles.addGoalButton} onPress={() => navigation.navigate("GoalSetup")}>
        <Text style={styles.addGoalText}>Set a goal</Text>
      </Pressable>

      <Text style={styles.notice}>
        Baselines, trends, and workouts show your own data compared with your own normal.
        Recommendations arrive in a later milestone.
      </Text>

      <Pressable style={styles.logoutButton} onPress={logout}>
        <Text style={styles.logoutText}>Log out</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 24, gap: 12 },
  greeting: { fontSize: 24, fontWeight: "600", marginTop: 12 },
  connectionCard: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#eee",
    borderRadius: 8,
    padding: 14,
    marginTop: 16,
  },
  connectionPlatform: { fontWeight: "600" },
  connectionFreshness: { color: "#888", fontSize: 12, marginTop: 2 },
  syncButton: { paddingHorizontal: 12, paddingVertical: 8 },
  syncButtonText: { fontWeight: "600" },
  connectCard: {
    borderWidth: 1,
    borderColor: "#111",
    borderStyle: "dashed",
    borderRadius: 8,
    padding: 14,
    marginTop: 16,
    alignItems: "center",
  },
  connectCardText: { fontWeight: "500" },
  tileGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  tile: {
    flexBasis: "48%",
    flexGrow: 1,
    borderWidth: 1,
    borderColor: "#111",
    borderRadius: 8,
    padding: 12,
    alignItems: "center",
  },
  viewDataText: { fontWeight: "600" },
  syncResult: { color: "#2e7d32", marginTop: 8 },
  error: { color: "#c0392b", marginTop: 8 },
  sectionTitle: { fontSize: 16, fontWeight: "600", marginTop: 16 },
  goalCard: {
    borderWidth: 1,
    borderColor: "#eee",
    borderRadius: 8,
    padding: 12,
    marginTop: 8,
  },
  goalType: { fontSize: 16, fontWeight: "500", textTransform: "capitalize" },
  goalDescription: { color: "#555", marginTop: 4 },
  empty: { color: "#888", marginTop: 8 },
  addGoalButton: {
    borderWidth: 1,
    borderColor: "#111",
    borderRadius: 8,
    padding: 12,
    alignItems: "center",
    marginTop: 12,
  },
  addGoalText: { fontWeight: "600" },
  notice: { color: "#888", fontSize: 12, marginTop: 24 },
  logoutButton: { marginTop: "auto", alignItems: "center", padding: 14 },
  logoutText: { color: "#c0392b", fontWeight: "600" },
});
