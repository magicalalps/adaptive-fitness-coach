export interface UserProfile {
  user_id: string;
  email: string;
  display_name: string | null;
  timezone: string;
  units_preference: "metric" | "imperial";
  birth_year: number | null;
  sex_at_birth: string | null;
}

export interface UserProfileUpdate {
  display_name?: string;
  timezone?: string;
  units_preference?: string;
  birth_year?: number;
  sex_at_birth?: string;
}
