export interface HealthStatus {
  status: string;
  service: string;
}

export interface DiscoveredItemDto {
  item_id: string;
  item_name: string;
  category: string;
  description: string;
  condition: string;
  general_locality: string;
  approximate_distance_km: number;
  owner: {
    user_id: string;
    display_name: string;
    avg_rating: number | null;
    review_count: number;
  };
}

export interface CandidateCycleDto {
  match_id: string;
  cycle_hash: string;
  exchange_type: string;
  participant_count: number;
  compatibility_score: number;
  reasons: string[];
  max_handover_distance_km: number | null;
  has_item_conflict: boolean;
  hops: Array<{
    giver_user_id: string;
    giver_display_name: string;
    receiver_user_id: string;
    receiver_display_name: string;
    item_id: string;
    item_name: string;
    item_condition: string;
    approximate_distance_km: number | null;
  }>;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function getAuthToken(): string | null {
  try {
    return window.localStorage.getItem("swapcircle_access_token");
  } catch {
    return null;
  }
}

export async function checkBackendHealth(): Promise<HealthStatus | null> {
  if (!import.meta.env.DEV && !API_BASE) {
    return null;
  }
  try {
    const res = await fetch(`${API_BASE}/api/v1/health`, {
      headers: { Accept: "application/json" },
    });
    if (!res.ok) return null;
    return (await res.json()) as HealthStatus;
  } catch {
    return null;
  }
}

export async function fetchLiveCandidateCycles(
  radiusKm = 20
): Promise<CandidateCycleDto[] | null> {
  const token = getAuthToken();
  if (!token) return null;
  try {
    const res = await fetch(`${API_BASE}/api/v1/matching/generate`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ radius_km: radiusKm }),
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { cycles: CandidateCycleDto[] };
    return data.cycles;
  } catch {
    return null;
  }
}

export async function dismissLiveCandidateCycle(matchId: string): Promise<boolean> {
  const token = getAuthToken();
  if (!token) return false;
  try {
    const res = await fetch(`${API_BASE}/api/v1/matching/cycles/${matchId}/dismiss`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function discoverLiveNearbyItems(
  radiusKm = 20
): Promise<DiscoveredItemDto[] | null> {
  const token = getAuthToken();
  if (!token) return null;
  try {
    const res = await fetch(
      `${API_BASE}/api/v1/locations/discover?radius_km=${encodeURIComponent(radiusKm)}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
    if (!res.ok) return null;
    const data = (await res.json()) as { items: DiscoveredItemDto[] };
    return data.items;
  } catch {
    return null;
  }
}
