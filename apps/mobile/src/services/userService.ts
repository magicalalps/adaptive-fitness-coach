import { api } from "./api";
import type { UserProfile, UserProfileUpdate } from "../types/user";

export function getMyProfile(): Promise<UserProfile> {
  return api.get<UserProfile>("/api/v1/users/me");
}

export function updateMyProfile(update: UserProfileUpdate): Promise<UserProfile> {
  return api.patch<UserProfile>("/api/v1/users/me", update);
}

/** The phone's IANA timezone, e.g. "Asia/Kolkata". */
export function deviceTimezone(): string | null {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone ?? null;
  } catch {
    return null;
  }
}

/**
 * Keeps the server's profile timezone in step with the phone, so analytics
 * group readings into the user's real local days. Returns the (possibly
 * updated) profile.
 */
export async function syncProfileTimezone(profile: UserProfile): Promise<UserProfile> {
  const tz = deviceTimezone();
  if (!tz || tz === profile.timezone) return profile;
  return updateMyProfile({ timezone: tz });
}
