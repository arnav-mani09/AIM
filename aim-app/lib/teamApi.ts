export type TeamSummary = {
  id: number;
  name: string;
  level?: string | null;
  season_label?: string | null;
  created_at: string;
};

export type TeamMembership = {
  id: number;
  role: string;
  can_manage_roster?: boolean;
  joined_at: string;
  team: TeamSummary;
};

export function canManageRoster(membership: Pick<TeamMembership, "role" | "can_manage_roster"> | null | undefined): boolean {
  if (!membership) return false;
  return typeof membership.can_manage_roster === "boolean"
    ? membership.can_manage_roster
    : ["coach", "admin"].includes(membership.role);
}

export type TeamInvite = {
  id: number;
  code: string;
  role: string;
  expires_at?: string | null;
  max_uses?: number | null;
  uses: number;
};

const baseUrl = process.env.NEXT_PUBLIC_BASE_URL ?? "http://127.0.0.1:8000";

export type ClipPlayerTouch = {
  player: string;
  touches: number;
  player_id?: number | null;
  team_id?: number | null;
  team?: string | null;
  jersey_number?: string | null;
};

export type ClipStatSummary = {
  total_possessions: number;
  players: ClipPlayerTouch[];
};

export type ClipPossessionContext = {
  possession_id: number;
  label: string;
  outcome?: string | null;
  player?: string | null;
  team?: string | null;
  start_second?: number | null;
  end_second?: number | null;
};

export type ClipRecord = {
  id: number;
  title: string;
  notes?: string | null;
  status: string;
  storage_url: string;
  team_id?: number | null;
  game_id?: number | null;
  uploaded_at: string;
  uploaded_by_id?: number | null;
  source_upload_id?: number | null;
  source_start_second?: number | null;
  source_end_second?: number | null;
  game_matchup?: string | null;
  game_scheduled_at?: string | null;
  stats_summary?: ClipStatSummary | null;
  possession_context?: ClipPossessionContext[];
};

export type GameUploadRecord = {
  id: number;
  title: string;
  notes?: string | null;
  status: string;
  storage_url: string;
  uploaded_at: string;
  size_bytes?: number | null;
  has_proxy?: boolean;
  processing_error?: string | null;
  duration_seconds?: number | null;
  game_id?: number | null;
  game_matchup?: string | null;
  game_scheduled_at?: string | null;
};

export type FilmUploadStarted = {
  upload: GameUploadRecord;
  part_size: number;
  part_count: number;
};

export type SignedPart = { part_number: number; url: string };
export type UploadedPart = { part_number: number; size: number };
export type PlaybackUrl = { url: string; expires_in: number };

export class TeamApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
    this.name = "TeamApiError";
  }
}

function errorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const detail = payload as { detail?: unknown; message?: unknown };
  if (typeof detail.detail === "string" && detail.detail) return detail.detail;
  if (Array.isArray(detail.detail) && detail.detail.length) {
    return detail.detail.map((item: unknown) => {
      if (!item || typeof item !== "object") return "Invalid value";
      const message = (item as { msg?: unknown }).msg;
      return typeof message === "string" && message ? message : "Invalid value";
    }).join(". ");
  }
  return typeof detail.message === "string" && detail.message ? detail.message : fallback;
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new TeamApiError(errorMessage(detail, "Request failed"), response.status);
  }
  return response.json() as Promise<T>;
}

export type FilmIntakeCapabilities = {
  link_import_enabled: boolean;
  link_import_status: "configured" | "disabled" | "unconfigured";
  link_import_message: string;
  max_size_bytes: number;
  content_types: string[];
};

export function fetchFilmIntakeCapabilities(
  token: string,
  teamId: number,
  signal?: AbortSignal,
): Promise<FilmIntakeCapabilities> {
  return request<FilmIntakeCapabilities>(`/api/v1/teams/${teamId}/film/capabilities`, token, { signal, cache: "no-store" });
}

export function importGameFilm(
  token: string,
  teamId: number,
  payload: {
    title: string;
    source_url: string;
    game_id?: number | null;
    client_request_id?: string | null;
    notes?: string | null;
    valley_jersey?: string | null;
    opponent_jersey?: string | null;
  },
): Promise<GameUploadRecord> {
  return boundedControl(undefined, (signal) => request<GameUploadRecord>(`/api/v1/teams/${teamId}/film/import`, token, {
    signal,
    method: "POST",
    body: JSON.stringify(payload),
  }), "Film import took too long. It may have succeeded. Refresh the film library to check; if needed, retry without changing your entries.", "Film import request cancelled");
}

export function fetchTeams(token: string): Promise<TeamMembership[]> {
  return request<TeamMembership[]>("/api/v1/teams", token);
}

export function createTeam(
  token: string,
  payload: { name: string; level?: string; season_label?: string; client_request_id?: string }
): Promise<TeamMembership> {
  return teamActionRequest("/api/v1/teams", token, {
    method: "POST",
    body: JSON.stringify(payload),
  }, "Team creation");
}

export function joinTeam(token: string, code: string): Promise<TeamMembership> {
  return teamActionRequest("/api/v1/teams/join", token, {
    method: "POST",
    body: JSON.stringify({ code }),
  }, "Joining the team");
}

export function createInvite(
  token: string,
  teamId: number,
  payload: { role?: string; expires_in_hours?: number; max_uses?: number }
): Promise<TeamInvite> {
  return boundedTeamRequest<TeamInvite>(`/api/v1/teams/${teamId}/invites`, token, {
    method: "POST",
    body: JSON.stringify(payload),
  }, "Generating the invite took too long and may have succeeded. No invite code was confirmed. Refresh before deliberately generating another code; an unused code may already exist.");
}

export async function uploadTeamClip(
  token: string,
  teamId: number,
  formData: FormData
): Promise<ClipRecord> {
  const response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/clips`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: formData,
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? "Failed to upload clip");
  }
  return response.json();
}

export async function fetchTeamClips(token: string, teamId: number): Promise<ClipRecord[]> {
  return boundedTeamRequest<ClipRecord[]>(`/api/v1/teams/${teamId}/clips`, token, {},
    "Loading clips took too long. Refresh the library to try again.");
}

export async function deleteClip(token: string, teamId: number, clipId: number): Promise<void> {
  return boundedControl(undefined, async (signal) => {
    const response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/clips/${clipId}`, {
      method: "DELETE", headers: { Authorization: `Bearer ${token}` }, signal,
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new TeamApiError(errorMessage(detail, "Failed to delete clip"), response.status);
    }
  }, "Deleting the clip took too long. It may have succeeded. Refresh the library to check before retrying.", "Clip deletion cancelled");
}

export async function fetchClip(token: string, teamId: number, clipId: number): Promise<ClipRecord> {
  const response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/clips/${clipId}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? "Failed to load clip");
  }
  return response.json();
}

async function boundedControl<T>(
  signal: AbortSignal | undefined,
  operation: (signal: AbortSignal) => Promise<T>,
  timeoutMessage: string,
  cancellationMessage: string,
): Promise<T> {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const onAbort = () => controller.abort();
  const cancelled = new Promise<never>((_, reject) => {
    controller.signal.addEventListener("abort", () => reject(new DOMException(cancellationMessage, "AbortError")), { once: true });
  });
  signal?.addEventListener("abort", onAbort, { once: true });
  try {
    if (signal?.aborted) controller.abort();
    else timer = setTimeout(() => controller.abort(new Error(timeoutMessage)), 30_000);
    const stopped = cancelled.catch((error) => { throw controller.signal.reason instanceof Error ? controller.signal.reason : error; });
    return await Promise.race([stopped, controller.signal.aborted ? stopped : operation(controller.signal)]);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

function uploadControl<T>(signal: AbortSignal | undefined, operation: (signal: AbortSignal) => Promise<T>): Promise<T> {
  return boundedControl(signal, operation, "Upload control request took too long. Resume to reconcile its state.", "Upload request cancelled");
}

function teamActionRequest(path: string, token: string, init: RequestInit, action: string): Promise<TeamMembership> {
  return boundedControl(undefined, (signal) => request<TeamMembership>(path, token, { ...init, signal }),
    `${action} took too long. It may have succeeded. Refresh your teams to check; if needed, retry without changing your entries.`,
    "Team request cancelled");
}

async function boundedTeamRequest<T>(path: string, token: string, init: RequestInit, timeoutMessage: string, ambiguityMessage?: string): Promise<T> {
  try {
    return await boundedControl(undefined, (signal) => request<T>(path, token, { ...init, signal }),
      timeoutMessage, "Request cancelled");
  } catch (error) {
    if (!ambiguityMessage || error instanceof TeamApiError || (error instanceof Error && error.message === timeoutMessage)) throw error;
    throw new Error(ambiguityMessage);
  }
}

function uploadRequest<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  return uploadControl(init.signal ?? undefined, (signal) => request<T>(path, token, { ...init, signal }));
}

export function startFilmUpload(
  token: string,
  teamId: number,
  payload: {
    title: string;
    notes?: string | null;
    game_id?: number | null;
    filename: string;
    content_type: string;
    size_bytes: number;
    client_request_id?: string | null;
    valley_jersey?: string | null;
    opponent_jersey?: string | null;
  },
  signal?: AbortSignal
): Promise<FilmUploadStarted> {
  return uploadRequest<FilmUploadStarted>(`/api/v1/teams/${teamId}/film/uploads`, token, {
    signal,
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function signFilmUploadParts(
  token: string,
  teamId: number,
  uploadId: number,
  partNumbers: number[],
  signal?: AbortSignal
): Promise<SignedPart[]> {
  return uploadRequest<SignedPart[]>(`/api/v1/teams/${teamId}/film/${uploadId}/upload/sign`, token, {
    signal,
    method: "POST",
    body: JSON.stringify({ part_numbers: partNumbers }),
  });
}

export function listFilmUploadParts(token: string, teamId: number, uploadId: number, signal?: AbortSignal): Promise<UploadedPart[]> {
  return uploadRequest<UploadedPart[]>(`/api/v1/teams/${teamId}/film/${uploadId}/upload/parts`, token, { signal });
}

export function completeFilmUpload(token: string, teamId: number, uploadId: number, signal?: AbortSignal): Promise<GameUploadRecord> {
  return uploadRequest<GameUploadRecord>(`/api/v1/teams/${teamId}/film/${uploadId}/upload/complete`, token, {
    signal,
    method: "POST",
  });
}

export async function abortFilmUpload(token: string, teamId: number, uploadId: number, signal?: AbortSignal): Promise<void> {
  return uploadControl(signal, async (signal) => {
    const response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/film/${uploadId}/upload`, {
      method: "DELETE",
      signal,
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      if (response.status === 404 && detail?.detail === "Upload not found") return;
      throw new TeamApiError(errorMessage(detail, "Failed to cancel upload"), response.status);
    }
  });
}

export function fetchFilmPlaybackUrl(token: string, teamId: number, uploadId: number): Promise<PlaybackUrl> {
  return request<PlaybackUrl>(`/api/v1/teams/${teamId}/film/${uploadId}/playback`, token);
}

export function fetchClipPlaybackUrl(token: string, teamId: number, clipId: number): Promise<PlaybackUrl> {
  return request<PlaybackUrl>(`/api/v1/teams/${teamId}/clips/${clipId}/playback`, token);
}

export async function fetchGameFilm(token: string, teamId: number): Promise<GameUploadRecord[]> {
  const response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/film`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? "Failed to load film");
  }
  return response.json();
}

export async function fetchGameUpload(token: string, teamId: number, uploadId: number, signal?: AbortSignal): Promise<GameUploadRecord> {
  return uploadRequest<GameUploadRecord>(`/api/v1/teams/${teamId}/film/${uploadId}`, token, { cache: "no-store", signal });
}

export function retryFilmProcessing(token: string, teamId: number, uploadId: number): Promise<GameUploadRecord> {
  return boundedTeamRequest<GameUploadRecord>(`/api/v1/teams/${teamId}/film/${uploadId}/processing/retry`, token, {
    method: "POST",
  }, "Retrying film processing took too long. It may have succeeded. Refresh the film status before deliberately retrying.");
}

export async function deleteGameFilm(token: string, teamId: number, uploadId: number): Promise<void> {
  return boundedControl(undefined, async (signal) => {
    const response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/film/${uploadId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
      signal,
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new TeamApiError(errorMessage(detail, "Failed to delete film"), response.status);
    }
  }, "Deleting the film took too long. It may have succeeded. Refresh the library to check before retrying.", "Film deletion cancelled");
}

export type FilmSegment = {
  id: number;
  upload_id: number;
  start_second: number;
  end_second: number;
  label?: string | null;
  confidence?: number | null;
  notes?: string | null;
  created_at: string;
};

export async function fetchFilmSegments(
  token: string,
  teamId: number,
  uploadId: number
): Promise<FilmSegment[]> {
  return boundedTeamRequest<FilmSegment[]>(`/api/v1/teams/${teamId}/film/${uploadId}/segments`, token, {},
    "Loading segments took too long. Refresh to try again.");
}

export async function createFilmSegment(
  token: string,
  teamId: number,
  uploadId: number,
  payload: { start_second: number; end_second: number; label?: string; notes?: string; client_request_id?: string }
): Promise<FilmSegment> {
  return boundedTeamRequest<FilmSegment>(`/api/v1/teams/${teamId}/film/${uploadId}/segments`, token, {
    method: "POST",
    body: JSON.stringify(payload),
  }, "Saving the segment took too long. It may have succeeded. Retry the unchanged draft to reconcile it.");
}

export async function publishFilmSegment(
  token: string,
  teamId: number,
  uploadId: number,
  segmentId: number,
  clientRequestId?: string,
): Promise<ClipRecord> {
  return boundedTeamRequest<ClipRecord>(
    `/api/v1/teams/${teamId}/film/${uploadId}/segments/${segmentId}/publish`, token, {
      method: "POST",
      ...(clientRequestId ? { body: JSON.stringify({ client_request_id: clientRequestId }) } : {}),
    }, "Publishing the clip took too long. It may have succeeded. Retry this publish action to reconcile it.");
}

export type PlayerRecord = {
  id: number;
  name: string;
  jersey_number: string;
  team_id?: number | null;
};

export type GameRecord = {
  id: number;
  matchup: string;
  scheduled_at: string;
  location?: string | null;
  home_team_id?: number | null;
  away_team_id?: number | null;
  primary_upload_id?: number | null;
};

export type ShotZone =
  | "restricted_area"
  | "paint"
  | "mid_range_left"
  | "mid_range_right"
  | "corner_three_left"
  | "corner_three_right"
  | "wing_three_left"
  | "wing_three_right"
  | "top_of_key_three";

export type PossessionSource = "manual" | "csv" | "ai";
export type ReviewStatus = "pending" | "confirmed" | "rejected";

export type PossessionRecord = {
  id: number;
  game_id: number;
  player_id?: number | null;
  player_name?: string | null;
  label: string;
  outcome?: string | null;
  shot_made?: boolean | null;
  shot_zone?: ShotZone | null;
  shot_x?: number | null;
  shot_y?: number | null;
  shot_value?: 2 | 3 | null;
  video_start_second?: number | null;
  video_end_second?: number | null;
  source: PossessionSource;
  review_status: ReviewStatus;
  created_by_id?: number | null;
  reviewed_by_id?: number | null;
  created_at: string;
  updated_at?: string | null;
};

export type ZoneStat = {
  zone: ShotZone;
  attempts: number;
  makes: number;
  fg_pct: number | null;
};

export type ShotChartRecord = {
  game_id: number;
  team_id: number;
  total_attempts: number;
  total_makes: number;
  overall_fg_pct: number | null;
  zones: ZoneStat[];
};

export function fetchPlayers(token: string, teamId: number): Promise<PlayerRecord[]> {
  return boundedTeamRequest<PlayerRecord[]>(`/api/v1/teams/${teamId}/players`, token, {},
    "Loading the roster took too long. Retry the roster refresh.");
}

export function createPlayer(
  token: string,
  teamId: number,
  payload: { name: string; jersey_number: string }
): Promise<PlayerRecord> {
  return boundedTeamRequest<PlayerRecord>(`/api/v1/teams/${teamId}/players`, token, {
    method: "POST",
    body: JSON.stringify(payload),
  }, "Saving the player took too long. It may have succeeded. Refresh the roster to check before retrying.");
}

export function fetchGames(token: string, teamId: number): Promise<GameRecord[]> {
  return request<GameRecord[]>(`/api/v1/teams/${teamId}/games`, token);
}

export function updatePlayer(
  token: string,
  teamId: number,
  playerId: number,
  payload: { name: string; jersey_number: string }
): Promise<PlayerRecord> {
  return boundedTeamRequest<PlayerRecord>(`/api/v1/teams/${teamId}/players/${playerId}`, token, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }, "Saving the player took too long. It may have succeeded. Refresh the roster to check before retrying.");
}

export function createGame(
  token: string,
  teamId: number,
  payload: { matchup: string; scheduled_at: string; location?: string; client_request_id?: string }
): Promise<GameRecord> {
  return boundedControl(undefined, (signal) => request<GameRecord>(`/api/v1/teams/${teamId}/games`, token, {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  }), "Game creation took too long. It may have succeeded. Retry the unchanged draft to reconcile it.", "Game creation cancelled");
}

export function associateGameFilm(token: string, teamId: number, uploadId: number, gameId: number | null): Promise<GameUploadRecord> {
  return boundedControl(undefined, (signal) => request<GameUploadRecord>(`/api/v1/teams/${teamId}/film/${uploadId}/game`, token, {
    method: "PATCH", body: JSON.stringify({ game_id: gameId }), signal,
  }), "Game association took too long. Check the film before retrying.", "Game association cancelled");
}

export function fetchGame(token: string, teamId: number, gameId: number): Promise<GameRecord> {
  return request<GameRecord>(`/api/v1/teams/${teamId}/games/${gameId}`, token);
}

export function fetchPossessions(
  token: string,
  teamId: number,
  gameId: number,
  opts?: { reviewStatus?: ReviewStatus; shotOnly?: boolean }
): Promise<PossessionRecord[]> {
  const params = new URLSearchParams();
  if (opts?.reviewStatus) params.set("review_status", opts.reviewStatus);
  if (opts?.shotOnly) params.set("shot_only", "true");
  const query = params.toString() ? `?${params.toString()}` : "";
  return request<PossessionRecord[]>(`/api/v1/teams/${teamId}/games/${gameId}/possessions${query}`, token);
}

export type PossessionPayload = {
  client_request_id?: string;
  player_id?: number | null;
  label?: string;
  outcome?: string;
  shot_made?: boolean;
  shot_zone?: ShotZone;
  shot_x?: number;
  shot_y?: number;
  shot_value?: 2 | 3;
  video_start_second?: number;
  video_end_second?: number;
};

export function createPossession(
  token: string,
  teamId: number,
  gameId: number,
  payload: PossessionPayload
): Promise<PossessionRecord> {
  return boundedTeamRequest<PossessionRecord>(`/api/v1/teams/${teamId}/games/${gameId}/possessions`, token, {
    method: "POST",
    body: JSON.stringify(payload),
  }, "Saving the possession took too long. It may have succeeded. Refresh the game before deliberately retrying.", "AIM couldn't confirm the possession save. It may have succeeded. Refresh and inspect the game before deliberately retrying. Nothing is retried automatically.");
}

export function updatePossession(
  token: string,
  teamId: number,
  gameId: number,
  possessionId: number,
  payload: Partial<PossessionPayload> & { review_status?: ReviewStatus }
): Promise<PossessionRecord> {
  return boundedTeamRequest<PossessionRecord>(
    `/api/v1/teams/${teamId}/games/${gameId}/possessions/${possessionId}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    "Updating the possession took too long. It may have succeeded. Refresh the game before deliberately retrying.",
    "AIM couldn't confirm the possession update. It may have succeeded. Refresh and inspect the game before deliberately retrying. Nothing is retried automatically."
  );
}

export async function deletePossession(
  token: string,
  teamId: number,
  gameId: number,
  possessionId: number
): Promise<void> {
  return boundedControl(undefined, async (signal) => {
    const response = await fetch(
      `${baseUrl}/api/v1/teams/${teamId}/games/${gameId}/possessions/${possessionId}`,
      {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
        signal,
      }
    );
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new TeamApiError(errorMessage(detail, "Failed to delete possession"), response.status);
    }
  }, "Deleting the possession took too long. It may have succeeded. Refresh the game before deliberately retrying.", "Possession deletion cancelled");
}

export function fetchShotChart(token: string, teamId: number, gameId: number): Promise<ShotChartRecord> {
  return request<ShotChartRecord>(`/api/v1/teams/${teamId}/games/${gameId}/shot-chart`, token);
}
