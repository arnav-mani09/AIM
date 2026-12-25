"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchGameFilm, GameUploadRecord } from "@/lib/teamApi";
import { filmStatusLabel } from "@/lib/filmIntake";

type Props = {
  gameId: number;
  teamId: number;
  films: GameUploadRecord[];
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
};

export function GameFilmStats({ gameId, teamId, films, loading, error, onRefresh }: Props) {
  const linked = films.filter((film) => film.game_id === gameId);
  return (
    <section aria-label="Automatic film stats" className="space-y-2 text-sm">
      <p className="font-semibold text-ink">Automatic film stats</p>
      <p className="text-xs text-subtext">Film review includes AIM-detected shots and coach corrections, separate from manually recorded game possessions. Each film has its own stats; films are not combined.</p>
      {loading && <p role="status">Loading linked films…</p>}
      {error && <p role="alert">Could not load linked films: {error} Previously loaded links remain available; an empty manual chart does not mean automatic stats are missing.</p>}
      {!loading && !error && linked.length === 0 && <p>No film is linked to this game. Add film in the film library; automatic stats are not stored in the manual chart.</p>}
      <ul className="space-y-2">
        {linked.map((film) => (
          <li key={film.id}>
            <Link className="font-semibold text-accent underline" href={`/dashboard/film/${film.id}/review?team=${teamId}`}>
              {film.title} — automatic stats & plays
            </Link>
            <span className="ml-2 text-xs text-subtext">Film #{film.id} · {filmStatusLabel(film.status)} (video status, not analysis readiness)</span>
            {film.processing_error && <p className="text-red-700">{film.processing_error}</p>}
          </li>
        ))}
      </ul>
      <button type="button" onClick={onRefresh} disabled={loading} className="text-xs underline disabled:opacity-50">Refresh linked films</button>
    </section>
  );
}

export function LinkedGameFilmStats({ token, teamId, gameId }: { token: string | null; teamId: number; gameId: number }) {
  const [result, setResult] = useState<{ token: string; teamId: number; films: GameUploadRecord[] } | null>(null);
  const [settled, setSettled] = useState<{ token: string; teamId: number; attempt: number; error: string | null } | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!token) return;
    let active = true;
    fetchGameFilm(token, teamId)
      .then((films) => {
        if (!active) return;
        setResult({ token, teamId, films });
        setSettled({ token, teamId, attempt, error: null });
      })
      .catch((failure) => {
        if (active) setSettled({ token, teamId, attempt, error: failure instanceof Error ? failure.message : "Film listing unavailable" });
      });
    return () => { active = false; };
  }, [token, teamId, attempt]);
  const scoped = result?.token === token && result?.teamId === teamId;
  const finished = settled?.token === token && settled?.teamId === teamId && settled?.attempt === attempt;
  return <GameFilmStats gameId={gameId} teamId={teamId} films={scoped ? result.films : []} loading={!finished} error={finished ? settled.error : null} onRefresh={() => setAttempt((value) => value + 1)} />;
}
