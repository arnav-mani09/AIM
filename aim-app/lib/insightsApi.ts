// Team insights (GET /api/v1/teams/{team}/insights?upload_ids=...): advanced shooting stats, a
// zone table, team rebound and turnover rates and plain-language scouting lines for Valley and the
// Opponent. Same shooting formulas and zone names as ml/tools/insights.py.

import { normalizeLine, type PointAvailability, type TeamSide } from "./reviewApi";

export type InsightZone = "rim" | "paint" | "midrange" | "corner3" | "above_break3" | "unknown" | "fg_unknown";

export type ZoneRow = PointAvailability & {
  zone: InsightZone;
  label: string;
  attempts: number;
  makes: number;
  fg_pct: number | null;
  /** Percent of the team's field goal tries. */
  share: number | null;
  points: number | null;
  points_known?: number;
  small_sample: boolean;
};

export type TeamInsights = PointAvailability & {
  games: number;
  pts: number | null;
  fgm: number;
  fga: number;
  fg2m: number;
  fg2a: number;
  fg3m?: number;
  fg3a?: number;
  ftm: number;
  fta: number;
  pts_per_game: number | null;
  fg_pct: number | null;
  fg3_pct: number | null;
  ft_pct: number | null;
  efg_pct: number | null;
  ts_pct: number | null;
  /** Free throw tries per field goal try. */
  ft_rate: number | null;
  /** Share of field goal tries that are 3s (0 to 1). */
  fg3a_rate: number | null;
  small_sample: boolean;
  /** Films with team rebounds and turnovers; the fields below are null when 0. */
  play_games?: number;
  rebound_games?: number;
  turnover_games?: number;
  oreb?: number | null;
  dreb?: number | null;
  reb?: number | null;
  to?: number | null;
  /** Turnovers per 100 possessions (FGA + 0.44 x FTA - OREB + TO). */
  tov_pct?: number | null;
  /** Share of available offensive / defensive rebounds the team got. */
  oreb_pct?: number | null;
  dreb_pct?: number | null;
  zones: ZoneRow[];
  lines: string[];
};

export type InsightsGame = {
  upload_id: number;
  title: string;
  uploaded_at: string;
  game_matchup?: string | null;
  game_scheduled_at?: string | null;
};

export type Insights = {
  games: InsightsGame[];
  /** Picked films whose shots aren't ready yet. */
  skipped: number;
  teams: Record<TeamSide, TeamInsights>;
  coming_soon: string[];
  /** Stat name to "fair" for numbers to read as rough (rebounds and turnovers). */
  quality?: Record<string, string>;
};

const baseUrl = process.env.NEXT_PUBLIC_BASE_URL ?? "http://127.0.0.1:8000";

/** Insights over the given films, or every ready film when none are given. */
export async function fetchInsights(token: string, teamId: number, uploadIds?: number[]): Promise<Insights> {
  const query = (uploadIds ?? []).map((id) => `upload_ids=${id}`).join("&");
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api/v1/teams/${teamId}/insights${query ? `?${query}` : ""}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    throw new Error("Can't reach AIM right now. Check your connection and try again.");
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? "Couldn't load the insights. Please try again.");
  }
  const data = await response.json() as Insights;
  const normalizeTeam = (team: TeamInsights): TeamInsights => {
    const pointsAvailable = team.games > 0 && team.point_coverage === "complete" && team.pts != null;
    const ready = team.games > 0;
    const valuesAvailable = ready && team.fg_value_coverage === "complete";
    const compatible = team.point_coverage !== undefined && team.fg_value_coverage !== undefined;
    return {
      ...normalizeLine(team, team.games > 0),
      pts_per_game: pointsAvailable ? team.pts_per_game : null,
      ts_pct: pointsAvailable ? team.ts_pct : null,
      efg_pct: ready && compatible && team.fg_unknown_m === 0 ? team.efg_pct : null,
      fg3_pct: valuesAvailable ? team.fg3_pct : null,
      fg3a_rate: valuesAvailable ? team.fg3a_rate : null,
      lines: ready && compatible ? team.lines : [],
      zones: !ready || !compatible ? [] : team.zones.map((zone) => ({
        ...zone,
        points: zone.point_coverage === "complete" ? zone.points : null,
        point_coverage: zone.point_coverage ?? "unavailable",
        fg_value_coverage: zone.fg_value_coverage ?? "unavailable",
      })),
    };
  };
  return { ...data, teams: { valley: normalizeTeam(data.teams.valley), opponent: normalizeTeam(data.teams.opponent) } };
}
