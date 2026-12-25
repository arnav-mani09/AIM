// API calls for the coach review screen: AIM's drafted shots, team rebounds and turnovers for one
// film, and the coach's fixes.
// In development, if the backend doesn't have these endpoints yet (404) or isn't running,
// the calls fall back to the fake data in lib/reviewMock.ts so the screen can still be built.

import { mockAddPlay, mockAddShot, mockFetchEvents, mockPatchEvent, mockSwapTeams } from "./reviewMock";

export type TeamSide = "valley" | "opponent";
export type ShotType = "fg2" | "fg3" | "fg_unknown" | "ft";
export type PointValueSource = "model" | "manual" | "legacy_unresolved" | null;
export type PointAvailability = {
  pts_known?: number;
  fg_unknown_a?: number;
  fg_unknown_m?: number;
  point_coverage?: CoverageState;
  fg_value_coverage?: CoverageState;
  point_coverage_games?: Partial<Record<CoverageState, number>>;
  fg_value_coverage_games?: Partial<Record<CoverageState, number>>;
};

export function normalizeShot(event: ShotEvent): ShotEvent {
  return event.shot_type === "fg_unknown" || (event.shot_type !== "ft" && event.point_value_source !== "model" && event.point_value_source !== "manual")
    ? { ...event, shot_type: "fg_unknown", zone: null }
    : event;
}

export function shotLabel(type: ShotType): string {
  return { fg2: "2-point FG", fg3: "3-point FG", fg_unknown: "FG — value unavailable", ft: "FT" }[type];
}

export function pointText(line: PointAvailability & { pts: number | null }): string {
  if (line.pts != null && line.point_coverage === "complete") return `${line.pts}`;
  return line.pts_known == null ? "Unavailable" : `Unavailable (${line.pts_known} known points)`;
}

export function pointCoverageText(line: PointAvailability): string {
  const cohort = (label: string, counts: PointAvailability["point_coverage_games"]) => counts && Object.keys(counts).length
    ? ` ${label} games: ${counts.complete ?? 0} complete / ${counts.partial ?? 0} partial / ${counts.unavailable ?? 0} unavailable.` : "";
  return `Point values: ${line.point_coverage ?? "unavailable"}; FG values: ${line.fg_value_coverage ?? "unavailable"}. ${line.fg_unknown_m ?? "Unavailable"} made / ${line.fg_unknown_a ?? "unavailable"} attempted FG with value unavailable. Classified 2PT/3PT counts are subtotals.${cohort("Point", line.point_coverage_games)}${cohort("FG value", line.fg_value_coverage_games)} Coverage describes recorded values, not full-film accuracy.`;
}

export function pointsPerGame(line: PointAvailability & { pts: number | null }, games: number): string {
  return line.pts != null && line.point_coverage === "complete" && games > 0 ? (line.pts / games).toFixed(1) : "Unavailable";
}

export function threePct(line: TeamLine): string {
  return line.fg_value_coverage !== "complete" || line.fg3a == null || line.fg3m == null ? "Unavailable" : line.fg3a > 0 ? `${Math.round(line.fg3m / line.fg3a * 100)}%` : "-";
}

export function classifiedThreeText(line: TeamLine): string {
  return line.fg3m == null || line.fg3a == null ? "Unavailable" : `${line.fg3m}/${line.fg3a} classified`;
}

export function normalizeLine<T extends TeamLine>(line: T, ready = true): T {
  const classified = line.fg_value_coverage !== undefined;
  return {
    ...line,
    pts: ready && line.point_coverage === "complete" ? line.pts : null,
    pts_known: ready ? line.pts_known : undefined,
    point_coverage: ready ? line.point_coverage ?? "unavailable" : "unavailable",
    fg_value_coverage: ready ? line.fg_value_coverage ?? "unavailable" : "unavailable",
    fg2a: classified ? line.fg2a : undefined,
    fg2m: classified ? line.fg2m : undefined,
    fg3a: classified ? line.fg3a : undefined,
    fg3m: classified ? line.fg3m : undefined,
    fg_unknown_a: line.fg_unknown_a ?? (line.fg_value_coverage === "complete" ? 0 : line.fga),
    fg_unknown_m: line.fg_unknown_m ?? (line.fg_value_coverage === "complete" ? 0 : line.fgm),
  };
}

function normalizeReview(data: ReviewData): ReviewData {
  return { ...data, events: data.events.map(normalizeShot), box_score: data.box_score ? {
    valley: normalizeLine(data.box_score.valley),
    opponent: normalizeLine(data.box_score.opponent),
  } : null };
}
export type EventStatus = "draft" | "confirmed" | "fixed" | "deleted";
/** Team offensive rebound, defensive rebound, turnover. */
export type PlayType = "oreb" | "dreb" | "to";
export type CoverageState = "unavailable" | "partial" | "complete";
export type PlayCoverage = { rebounds: CoverageState; turnovers: CoverageState };

/** A team rebound or turnover AIM drafted (or the coach added). Not tied to a player yet. */
export type PlayEvent = {
  id: number;
  type: PlayType;
  t: number;
  team: TeamSide;
  confidence: number;
  status: EventStatus;
};

export type ShotEvent = {
  id: number;
  type: "shot";
  t: number;
  team: TeamSide;
  shot_type: ShotType;
  point_value_source?: PointValueSource;
  made: boolean;
  confidence: number;
  player_number: number | null;
  status: EventStatus;
  // Where the shooter's feet were, in feet on a half court with the rim at (0, 0): x to the right as
  // you face the basket, y out toward half court. Missing for free throws, shots added by hand and
  // shots where AIM found no shooter. Coach fixes don't move it.
  x?: number | null;
  y?: number | null;
  zone?: string | null;
};

export type TeamLine = PointAvailability & {
  fgm: number;
  fga: number;
  fg3m?: number;
  fg3a?: number;
  ftm: number;
  fta: number;
  fg2a?: number;
  fg2m?: number;
  pts: number | null;
  /** Team rebounds and turnovers. Null for a film drafted before AIM found them (rerun to add). */
  oreb?: number | null;
  dreb?: number | null;
  reb?: number | null;
  to?: number | null;
};

export type ReviewData = {
  status: "pending" | "ready" | "failed";
  events: ShotEvent[];
  /** Team rebounds and turnovers. */
  plays?: PlayEvent[];
  /** False for a film drafted before AIM found rebounds and turnovers: rerun to add them. */
  has_plays?: boolean;
  play_coverage?: PlayCoverage;
  box_score: { valley: TeamLine; opponent: TeamLine } | null;
  /** True when AIM had no jersey colors and guessed which team is Valley. */
  teams_guessed?: boolean;
};

export type EventPatch = Partial<Pick<ShotEvent, "made" | "team" | "shot_type" | "player_number" | "status" | "t">>;
export type NewShot = Pick<ShotEvent, "t" | "team" | "shot_type" | "made"> & { client_request_id?: string };
export type PlayPatch = Partial<Pick<PlayEvent, "team" | "status" | "t">>;
export type NewPlay = Pick<PlayEvent, "t" | "team" | "type"> & { client_request_id?: string };

const baseUrl = process.env.NEXT_PUBLIC_BASE_URL ?? "http://127.0.0.1:8000";
const isDev = process.env.NODE_ENV === "development";

// Film routes live under the team, like the rest of the film API.
const eventsPath = (teamId: number, uploadId: number) => `/api/v1/teams/${teamId}/film/${uploadId}/events`;

class NotAvailable extends Error {}

async function call<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  if (init?.method && init.method !== "GET") return mutation<T>(path, token, init);
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(init?.headers ?? {}) },
    });
  } catch {
    if (isDev) throw new NotAvailable("Can't reach AIM right now. Check your connection and try again.");
    throw new Error("Can't reach AIM right now. Check your connection and try again.");
  }
  if (response.status === 404 && isDev) throw new NotAvailable("That film or event is no longer available.");
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? detail.message ?? "Something went wrong. Please try again.");
  }
  return response.json() as Promise<T>;
}

async function mutation<T>(path: string, token: string, init: RequestInit): Promise<T> {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const guidance = "The change may have succeeded. Refresh and inspect the latest review before deliberately retrying. Nothing is retried automatically.";
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      controller.abort();
      reject(new Error(`AIM took too long to respond. ${guidance}`));
    }, 30_000);
  });
  try {
    return await Promise.race([timeout, (async () => {
      let response: Response;
      try {
        response = await fetch(`${baseUrl}${path}`, {
          ...init,
          signal: controller.signal,
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(init.headers ?? {}) },
        });
      } catch {
        throw new Error(`Can't reach AIM right now. ${guidance}`);
      }
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        const message = typeof detail?.detail === "string" ? detail.detail : typeof detail?.message === "string" ? detail.message : "AIM couldn't confirm the change.";
        throw new Error(`${message} ${guidance}`);
      }
      try {
        return await response.json() as T;
      } catch {
        throw new Error(`AIM's confirmation couldn't be read. ${guidance}`);
      }
    })()]);
  } finally {
    clearTimeout(timer);
  }
}

const mockScopes = new Set<string>();
const realScopes = new Set<string>();
const reviewScope = (token: string, teamId: number, uploadId: number) => JSON.stringify([token, teamId, uploadId]);

/** Scoped development mock state. Legacy no-argument calls safely return false. */
export function isUsingMock(token?: string, teamId?: number, uploadId?: number): boolean {
  return token !== undefined && teamId !== undefined && uploadId !== undefined
    && mockScopes.has(reviewScope(token, teamId, uploadId));
}

export function forceMock(token?: string, teamId?: number, uploadId?: number): void {
  if (isDev && token !== undefined && teamId !== undefined && uploadId !== undefined) {
    mockScopes.add(reviewScope(token, teamId, uploadId));
  }
}

async function withMock<T>(scope: string, real: () => Promise<T>, fake: () => Promise<T>, allowFallback = false): Promise<T> {
  if (mockScopes.has(scope)) return fake();
  try {
    return await real();
  } catch (err) {
    if (allowFallback && err instanceof NotAvailable) {
      mockScopes.add(scope);
      return fake();
    }
    throw err;
  }
}

export function fetchReviewEvents(token: string, teamId: number, uploadId: number): Promise<ReviewData> {
  const scope = reviewScope(token, teamId, uploadId);
  return withMock(scope, async () => {
    const result = await call<ReviewData>(eventsPath(teamId, uploadId), token);
    realScopes.add(scope);
    return normalizeReview(result);
  }, mockFetchEvents, !realScopes.has(scope));
}

export function patchReviewEvent(
  token: string,
  teamId: number,
  uploadId: number,
  eventId: number,
  patch: EventPatch,
): Promise<ShotEvent> {
  return withMock(reviewScope(token, teamId, uploadId),
    async () => normalizeShot(await call<ShotEvent>(`${eventsPath(teamId, uploadId)}/${eventId}`, token, { method: "PATCH", body: JSON.stringify(patch) })),
    () => mockPatchEvent(eventId, patch),
  );
}

/** Fix a rebound or turnover. Switching a rebound's team also switches offensive and defensive. */
export function patchReviewPlay(
  token: string,
  teamId: number,
  uploadId: number,
  playId: number,
  patch: PlayPatch,
): Promise<PlayEvent> {
  return withMock(reviewScope(token, teamId, uploadId),
    () => call<PlayEvent>(`${eventsPath(teamId, uploadId)}/${playId}`, token, { method: "PATCH", body: JSON.stringify(patch) }),
    () => mockPatchEvent(playId, patch) as unknown as Promise<PlayEvent>,
  );
}

export function addReviewPlay(token: string, teamId: number, uploadId: number, play: NewPlay): Promise<PlayEvent> {
  return withMock(reviewScope(token, teamId, uploadId),
    () =>
      call<PlayEvent>(`/api/v1/teams/${teamId}/film/${uploadId}/plays`, token, {
        method: "POST",
        body: JSON.stringify(play),
      }),
    () => mockAddPlay(play),
  );
}

export function addReviewShot(token: string, teamId: number, uploadId: number, shot: NewShot): Promise<ShotEvent> {
  return withMock(reviewScope(token, teamId, uploadId),
    async () => normalizeShot(await call<ShotEvent>(eventsPath(teamId, uploadId), token, { method: "POST", body: JSON.stringify(shot) })),
    () => mockAddShot(shot),
  );
}

/** Find the shots again from the film's tracks. Shots a coach already reviewed are kept. */
export function rerunReviewEvents(token: string, teamId: number, uploadId: number): Promise<ReviewData> {
  return withMock(reviewScope(token, teamId, uploadId),
    async () => normalizeReview(await call<ReviewData>(`${eventsPath(teamId, uploadId)}/rerun`, token, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    })),
    mockFetchEvents,
  );
}

/** Flip Valley and Opponent on every shot, for when AIM picked the wrong team. */
export function swapReviewTeams(token: string, teamId: number, uploadId: number, requestId?: string): Promise<ReviewData> {
  return withMock(reviewScope(token, teamId, uploadId),
    async () => normalizeReview(await call<ReviewData>(`${eventsPath(teamId, uploadId)}/swap-teams`, token, { method: "POST", ...(requestId ? { body: JSON.stringify({ client_request_id: requestId }) } : {}) })),
    mockSwapTeams,
  );
}

/** Box score from the shots and plays on screen, so it updates the moment a coach fixes
 * something. Without plays (hasPlays false) rebounds and turnovers stay null, not 0. */
export function playCoverage(data: ReviewData | null | undefined, plays: PlayEvent[]): PlayCoverage {
  const category = (name: keyof PlayCoverage, observed: boolean): CoverageState => {
    const state = data?.play_coverage?.[name];
    if (state === "complete" || state === "partial") return state;
    return observed ? "partial" : "unavailable";
  };
  return {
    rebounds: category("rebounds", plays.some((play) => play.type === "oreb" || play.type === "dreb")),
    turnovers: category("turnovers", plays.some((play) => play.type === "to")),
  };
}

export function boxScore(events: ShotEvent[], plays: PlayEvent[] = [], availability: boolean | PlayCoverage = false, ready = true): Record<TeamSide, TeamLine> {
  const coverage = typeof availability === "boolean"
    ? { rebounds: availability, turnovers: availability }
    : { rebounds: availability.rebounds !== "unavailable", turnovers: availability.turnovers !== "unavailable" };
  const empty = (): TeamLine => ({
    fgm: 0,
    fga: 0,
    fg3m: 0,
    fg3a: 0,
    ftm: 0,
    fta: 0,
    pts: 0,
    pts_known: 0,
    fg2a: 0,
    fg2m: 0,
    fg_unknown_a: 0,
    fg_unknown_m: 0,
    point_coverage: "complete",
    fg_value_coverage: "complete",
    oreb: coverage.rebounds ? 0 : null,
    dreb: coverage.rebounds ? 0 : null,
    reb: coverage.rebounds ? 0 : null,
    to: coverage.turnovers ? 0 : null,
  });
  const lines: Record<TeamSide, TeamLine> = { valley: empty(), opponent: empty() };
  if (coverage.rebounds || coverage.turnovers) {
    for (const p of plays) {
      if (p.status === "deleted") continue;
      if (p.type === "to" ? !coverage.turnovers : !coverage.rebounds) continue;
      const line = lines[p.team];
      line[p.type] = (line[p.type] ?? 0) + 1;
      if (p.type !== "to") line.reb = (line.reb ?? 0) + 1;
    }
  }
  for (const raw of events) {
    const e = normalizeShot(raw);
    if (e.status === "deleted") continue;
    const line = lines[e.team];
    if (e.shot_type === "ft") {
      line.fta += 1;
      if (e.made) {
        line.ftm += 1;
        line.pts_known! += 1;
      }
      continue;
    }
    line.fga += 1;
    if (e.shot_type === "fg3") line.fg3a! += 1;
    if (e.shot_type === "fg2") line.fg2a! += 1;
    if (e.shot_type === "fg_unknown") line.fg_unknown_a! += 1;
    if (e.made) {
      line.fgm += 1;
      if (e.shot_type === "fg2") { line.pts_known! += 2; line.fg2m! += 1; }
      if (e.shot_type === "fg3") line.pts_known! += 3;
      if (e.shot_type === "fg_unknown") line.fg_unknown_m! += 1;
      if (e.shot_type === "fg3") line.fg3m! += 1;
    }
  }
  for (const line of Object.values(lines)) {
    line.pts = ready && !line.fg_unknown_m ? line.pts_known! : null;
    line.point_coverage = !ready ? "unavailable" : !line.fg_unknown_m ? "complete" : line.pts_known! > 0 ? "partial" : "unavailable";
    line.fg_value_coverage = !ready ? "unavailable" : !line.fg_unknown_a ? "complete" : line.fga > line.fg_unknown_a! ? "partial" : "unavailable";
    if (!ready) line.pts_known = undefined;
  }
  return lines;
}
