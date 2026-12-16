import { api } from "./api";
import type { FitnessGoal, FitnessGoalCreate } from "../types/fitnessGoal";

export function listGoals(): Promise<FitnessGoal[]> {
  return api.get<FitnessGoal[]>("/api/v1/goals");
}

export function createGoal(goal: FitnessGoalCreate): Promise<FitnessGoal> {
  return api.post<FitnessGoal>("/api/v1/goals", goal);
}
