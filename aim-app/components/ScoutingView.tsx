"use client";

// Scouting: the coach picks the games against the team they're scouting (opponents differ by game,
// so AIM can't group them on its own yet) and sees that opponent's shooting tendencies, zones and
// scouting notes. Below it, our own season tendencies from every game with film.

import { useEffect, useState } from "react";
import Link from "next/link";

import { TeamInsightsCard } from "@/components/InsightsPanel";
import { formatLocalDateTime } from "@/lib/dateTime";
import { fetchInsights, Insights } from "@/lib/insightsApi";

export function ScoutingView({ token, teamId }: { token: string; teamId: number }) {
  const [attempt, setAttempt] = useState(0);
  return (
    <ScopedScoutingView
      key={JSON.stringify([token, teamId, attempt])}
      token={token}
      teamId={teamId}
      onRetry={() => setAttempt((current) => current + 1)}
    />
  );
}

function ScopedScoutingView({ token, teamId, onRetry }: { token: string; teamId: number; onRetry: () => void }) {
  const [season, setSeason] = useState<Insights | null>(null);
  const [seasonError, setSeasonError] = useState<string | null>(null);
  const [picked, setPicked] = useState<number[]>([]);
  const [view, setView] = useState<"opponent" | "us">("opponent");

  useEffect(() => {
    let live = true;
    fetchInsights(token, teamId)
      .then((data) => live && setSeason(data))
      .catch((err) => live && setSeasonError(err instanceof Error ? err.message : "Couldn't load your games."));
    return () => {
      live = false;
    };
  }, [token, teamId]);

  const key = [...picked].sort((a, b) => a - b).join(",");
  if (seasonError) return (
    <div className="dashboard-empty">
      <p role="alert" className="text-red-700">{seasonError}</p>
      <button type="button" className="mt-3 font-semibold text-accent" onClick={onRetry}>Try again</button>
    </div>
  );
  if (!season) return <p role="status" className="dashboard-empty text-subtext">Loading games…</p>;

  if (season.games.length === 0) {
    return (
      <div className="dashboard-empty">
        <p className="font-semibold text-ink">No games yet</p>
        <p className="mt-1 text-subtext">
          Upload a game film and AIM will read every shot. Scouting reports build from there.
        </p>
        <Link
          href="/dashboard?tab=film"
          className="mt-4 inline-block rounded-2xl bg-accent px-4 py-2 font-semibold text-white"
        >
          Upload a game
        </Link>
      </div>
    );
  }

  const toggle = (id: number) =>
    setPicked((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));

  return (
    <div className="flex flex-col gap-6">
      <div role="group" aria-label="Scouting report type" className="dashboard-segment-control text-sm">
        {(
          [
            ["opponent", "Scout an opponent"],
            ["us", "Our team"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            onClick={() => setView(value)}
            aria-pressed={view === value}
            className={`rounded-full px-4 py-2 font-semibold ${
              view === value ? "bg-accent text-white" : "border border-stroke text-ink"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {view === "opponent" ? (
        <>
          <section className="section-card">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="dashboard-eyebrow">Report sources</p>
                <h2 className="text-xl font-semibold text-ink">Choose games to scout</h2>
              </div>
              <span className="pill" role="status">{picked.length} selected</span>
            </div>
            <p className="text-sm text-subtext">
              Check every game you have against the team you&apos;re scouting. AIM adds up their shots from those
              games.
            </p>
            <ul className="mt-4 grid gap-2 sm:grid-cols-2">
              {season.games.map((g) => (
                <li key={g.upload_id}>
                  <label
                    className={`flex cursor-pointer items-start gap-3 rounded-xl border px-4 py-3 text-sm ${
                      picked.includes(g.upload_id) ? "border-accent bg-tint" : "border-stroke"
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="mt-1 h-4 w-4 shrink-0"
                      checked={picked.includes(g.upload_id)}
                      onChange={() => toggle(g.upload_id)}
                    />
                    <span className="flex flex-col">
                      <span className="font-semibold text-ink">{g.game_matchup ?? g.title}</span>
                      <span className="text-xs text-subtext">
                        {formatLocalDateTime(g.game_scheduled_at ?? g.uploaded_at)}
                      </span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          </section>

          {!key ? (
            <p className="dashboard-empty text-subtext">
              Pick one or more games above to see the opponent&apos;s tendencies.
            </p>
          ) : (
            <OpponentReport key={key} token={token} teamId={teamId} selection={key} />
          )}
        </>
      ) : (
        <section className="section-card">
          <p className="dashboard-eyebrow">Season perspective</p>
          <h2 className="text-xl font-semibold text-ink">Our team this season</h2>
          <p className="mb-4 text-sm text-subtext">
            Valley&apos;s shooting over all {season.games.length} {season.games.length === 1 ? "game" : "games"} with
            film. Player tendencies come once AIM reads jersey numbers on the site.
          </p>
          <TeamInsightsCard team={season.teams.valley} name="Valley" comingSoon={season.coming_soon} />
        </section>
      )}
    </div>
  );
}

function OpponentReport({ token, teamId, selection }: { token: string; teamId: number; selection: string }) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ attempt: number; data?: Insights; error?: string } | null>(null);

  useEffect(() => {
    let live = true;
    fetchInsights(token, teamId, selection.split(",").map(Number))
      .then((data) => live && setResult({ attempt, data }))
      .catch((error) => live && setResult({
        attempt,
        error: error instanceof Error ? error.message : "Couldn't load the report.",
      }));
    return () => { live = false; };
  }, [token, teamId, selection, attempt]);

  if (result?.attempt !== attempt) {
    return <p role="status" className="dashboard-empty text-subtext">Building the report…</p>;
  }
  if (result.error) return (
    <div className="dashboard-empty">
      <p role="alert" className="text-red-700">{result.error}</p>
      <button type="button" className="mt-3 font-semibold text-accent" onClick={() => setAttempt((current) => current + 1)}>
        Try again
      </button>
    </div>
  );
  const report = result.data;
  if (!report) return null;
  return (
    <section className="section-card">
      <p className="dashboard-eyebrow">Scouting report</p>
      <h2 className="text-xl font-semibold text-ink">Opponent tendencies</h2>
      <p className="mb-4 text-sm text-subtext">
        From {report.games.length} {report.games.length === 1 ? "game" : "games"}.
        {report.skipped > 0 && ` ${report.skipped} picked film${report.skipped === 1 ? " is" : "s are"} still processing.`}{" "}
        Built from the shots AIM found plus your fixes.
      </p>
      <TeamInsightsCard team={report.teams.opponent} name="Opponent" comingSoon={report.coming_soon} />
    </section>
  );
}
