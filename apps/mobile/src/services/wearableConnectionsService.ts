import { api } from "./api";
import type { SourcePlatform, WearableConnection } from "../types/ingestion";

export function listConnections(): Promise<WearableConnection[]> {
  return api.get<WearableConnection[]>("/api/v1/wearable-connections");
}

export function connect(
  platform: SourcePlatform,
  grantedScopes: string[]
): Promise<WearableConnection> {
  return api.post<WearableConnection>("/api/v1/wearable-connections", {
    platform,
    granted_scopes: grantedScopes,
  });
}

export function disconnect(connectionId: string): Promise<WearableConnection> {
  return api.delete<WearableConnection>(`/api/v1/wearable-connections/${connectionId}`);
}
