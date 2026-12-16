import { api } from "./api";
import { clearTokens, getRefreshToken, saveTokens } from "./tokenStorage";
import type { TokenPair } from "../types/auth";

export async function register(email: string, password: string): Promise<TokenPair> {
  const tokens = await api.post<TokenPair>("/api/v1/auth/register", { email, password }, false);
  await saveTokens(tokens);
  return tokens;
}

export async function login(email: string, password: string): Promise<TokenPair> {
  const tokens = await api.post<TokenPair>("/api/v1/auth/login", { email, password }, false);
  await saveTokens(tokens);
  return tokens;
}

export async function logout(): Promise<void> {
  const refreshToken = await getRefreshToken();
  if (refreshToken) {
    await api.post("/api/v1/auth/logout", { refresh_token: refreshToken }, false).catch(() => {
      // Best-effort server-side revocation — local tokens are cleared regardless.
    });
  }
  await clearTokens();
}
