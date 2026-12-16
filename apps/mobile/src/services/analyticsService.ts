import { api } from "./api";
import type {
  BaselinesResponse,
  RunningAnalyticsResponse,
  TrendsResponse,
  WorkoutAnalyticsResponse,
} from "../types/analytics";

export function getBaselines(): Promise<BaselinesResponse> {
  return api.get<BaselinesResponse>("/api/v1/analytics/baselines");
}

export function getTrends(): Promise<TrendsResponse> {
  return api.get<TrendsResponse>("/api/v1/analytics/trends");
}

export function getWorkoutAnalytics(): Promise<WorkoutAnalyticsResponse> {
  return api.get<WorkoutAnalyticsResponse>("/api/v1/analytics/workouts");
}

export function getRunningAnalytics(): Promise<RunningAnalyticsResponse> {
  return api.get<RunningAnalyticsResponse>("/api/v1/analytics/running");
}
