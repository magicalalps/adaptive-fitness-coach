export type GoalType =
  | "improve_running_time"
  | "increase_strength_consistency"
  | "general_fitness"
  | "hybrid_fitness";

export type GoalStatus = "active" | "completed" | "abandoned";

export interface FitnessGoal {
  id: string;
  goal_type: GoalType;
  description: string | null;
  target_value: number | null;
  target_unit: string | null;
  target_date: string | null;
  status: GoalStatus;
  created_at: string;
  updated_at: string;
}

export interface FitnessGoalCreate {
  goal_type: GoalType;
  description?: string;
  target_value?: number;
  target_unit?: string;
  target_date?: string;
}
