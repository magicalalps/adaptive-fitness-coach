import { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { createGoal } from "../services/goalsService";
import type { GoalType } from "../types/fitnessGoal";
import type { MainStackParamList } from "../navigation/RootNavigator";

type Props = NativeStackScreenProps<MainStackParamList, "GoalSetup">;

const GOAL_OPTIONS: { type: GoalType; label: string }[] = [
  { type: "improve_running_time", label: "Improve a running time" },
  { type: "increase_strength_consistency", label: "Train strength consistently" },
  { type: "hybrid_fitness", label: "Balance running + strength" },
  { type: "general_fitness", label: "General fitness" },
];

export default function GoalSetupScreen({ navigation }: Props) {
  const [goalType, setGoalType] = useState<GoalType | null>(null);
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async () => {
    if (!goalType) {
      setError("Pick a goal to continue.");
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      await createGoal({ goal_type: goalType, description: description.trim() || undefined });
      navigation.replace("Home");
    } catch {
      setError("Couldn't save your goal. Try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>What's your main goal?</Text>
      <View style={styles.options}>
        {GOAL_OPTIONS.map((option) => (
          <Pressable
            key={option.type}
            style={[styles.option, goalType === option.type && styles.optionSelected]}
            onPress={() => setGoalType(option.type)}
          >
            <Text style={goalType === option.type ? styles.optionTextSelected : styles.optionText}>
              {option.label}
            </Text>
          </Pressable>
        ))}
      </View>
      <TextInput
        style={styles.input}
        placeholder="Add detail (optional)"
        value={description}
        onChangeText={setDescription}
      />
      {error && <Text style={styles.error}>{error}</Text>}
      <Pressable style={styles.button} onPress={handleSubmit} disabled={isSubmitting}>
        <Text style={styles.buttonText}>{isSubmitting ? "Saving..." : "Continue"}</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", padding: 24, gap: 12 },
  title: { fontSize: 24, fontWeight: "600", marginBottom: 16 },
  options: { gap: 10, marginBottom: 12 },
  option: {
    borderWidth: 1,
    borderColor: "#ccc",
    borderRadius: 8,
    padding: 14,
  },
  optionSelected: { borderColor: "#111", backgroundColor: "#111" },
  optionText: { fontSize: 16 },
  optionTextSelected: { fontSize: 16, color: "#fff", fontWeight: "600" },
  input: {
    borderWidth: 1,
    borderColor: "#ccc",
    borderRadius: 8,
    padding: 12,
    fontSize: 16,
  },
  button: {
    backgroundColor: "#111",
    borderRadius: 8,
    padding: 14,
    alignItems: "center",
    marginTop: 8,
  },
  buttonText: { color: "#fff", fontSize: 16, fontWeight: "600" },
  error: { color: "#c0392b" },
});
