"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { GameRecord, GameUploadRecord } from "@/lib/teamApi";
import GameSelector, { selectedGameId } from "@/components/GameSelector";
import { formatLocalDateTime } from "@/lib/dateTime";
import { filmStatusLabel } from "@/lib/filmIntake";

type Props = {
  films: GameUploadRecord[];
  teamId: number | "";
  loading: boolean;
  error: string | null;
  onDelete: (uploadId: number) => Promise<void>;
  onRefresh: () => void;
  games?: GameRecord[];
  onAssociate?: (uploadId: number, gameId: number | null) => Promise<void>;
};

export default function FilmLibrary(props: Props) {
  return <TeamFilmLibrary key={props.teamId} {...props} />;
}

function TeamFilmLibrary({ films, teamId, loading, error, onDelete, onRefresh, games = [], onAssociate }: Props) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const pendingDeletes = useRef(new Set<number>());
  const [removing, setRemoving] = useState(new Set<number>());
  const [deleteErrors, setDeleteErrors] = useState<Record<number, string>>({});

  async function removeFilm(uploadId: number) {
    if (teamId === "" || pendingDeletes.current.has(uploadId)) return;
    pendingDeletes.current.add(uploadId);
    setRemoving(new Set(pendingDeletes.current));
    setDeleteErrors((previous) => {
      const next = { ...previous };
      delete next[uploadId];
      return next;
    });
    try {
      await onDelete(uploadId);
    } catch (error) {
      setDeleteErrors((previous) => ({
        ...previous,
        [uploadId]: error instanceof Error && error.message
          ? error.message
          : "Could not remove this film. Please try again.",
      }));
    } finally {
      pendingDeletes.current.delete(uploadId);
      setRemoving(new Set(pendingDeletes.current));
    }
  }

  const visible = films.filter((film) => {
    const matches = `${film.title} ${film.game_matchup ?? ""}`.toLowerCase().includes(query.trim().toLowerCase());
    return matches && (filter === "all" || (filter === "ready" ? film.status === "ready" : film.status !== "ready"));
  });

  return (
    <section className="section-card" aria-labelledby="film-library-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="film-library-heading" className="text-xl font-semibold tracking-tight text-ink">Your film library</h2>
          <p className="mt-1 text-sm text-subtext">Open film to watch or create clips. Automatic stats & plays includes AIM-detected shots and coach corrections for that film; manual game possessions is a separate chart. Video status does not indicate analysis readiness.</p>
        </div>
        <button type="button" onClick={onRefresh} disabled={loading || teamId === ""} className="rounded-xl border border-stroke px-3 py-2 text-sm font-medium text-ink disabled:opacity-50">Refresh library</button>
      </div>
      {teamId !== "" && (
        <div className="mt-5 flex flex-col gap-3 sm:flex-row">
          <label className="flex-1">
            <span className="sr-only">Search game film</span>
            <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by game or opponent…" className="w-full rounded-xl border border-stroke bg-white px-3 py-2.5 text-sm" />
          </label>
          <label>
            <span className="sr-only">Filter film by status</span>
            <select value={filter} onChange={(event) => setFilter(event.target.value)} className="w-full rounded-xl border border-stroke bg-white px-3 py-2.5 text-sm sm:w-44">
              <option value="all">All film</option><option value="ready">Video ready</option><option value="pending">In progress / issues</option>
            </select>
          </label>
        </div>
      )}
      <div className="mt-5" aria-live="polite">
        {error && <p role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error} Your last loaded films are kept below.</p>}
        {teamId === "" ? (
          <p className="rounded-xl border border-dashed border-stroke p-8 text-center text-sm text-subtext">Choose a team to see its game film.</p>
        ) : loading && films.length === 0 ? (
          <p role="status" className="py-8 text-center text-sm text-subtext">Loading your film library…</p>
        ) : !error && films.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-stroke bg-slate-50 px-6 py-10 text-center">
            <p className="font-semibold text-ink">Your next game starts here</p>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-subtext">Add a download link or choose a video above. No email attachments or box score required.</p>
          </div>
        ) : visible.length === 0 && films.length > 0 ? (
          <p className="py-8 text-center text-sm text-subtext">No games match your search. Try another title or filter.</p>
        ) : (
          <ul className="grid gap-3 lg:grid-cols-2">
            {visible.map((film) => (
              <li key={film.id} className="flex min-w-0 flex-col rounded-2xl border border-stroke bg-white p-4 transition-shadow hover:shadow-sm">
                <div className="flex items-start gap-3">
                  <div aria-hidden="true" className="flex h-12 w-14 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-white">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="m10 8 6 4-6 4Z" /></svg>
                  </div>
                  <div className="min-w-0 flex-1">
                    <Link href={`/dashboard/film/${film.id}?team=${teamId}`} className="break-words font-semibold text-ink hover:text-accent">{film.title}</Link>
                    <p className="mt-1 text-xs leading-5 text-subtext">{formatLocalDateTime(film.uploaded_at)}</p>
                    {film.game_matchup && <p className="truncate text-xs text-subtext">{film.game_matchup}</p>}
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <span className={`rounded-md px-2 py-1 text-xs font-medium ${film.status === "ready" ? "bg-emerald-50 text-emerald-800" : film.status === "error" ? "bg-red-50 text-red-700" : "bg-slate-100 text-slate-700"}`}>{filmStatusLabel(film.status)}</span>
                  {film.duration_seconds != null && <span className="text-xs text-subtext">{Math.ceil(film.duration_seconds / 60)} min</span>}
                </div>
                {film.notes && <p className="mt-3 line-clamp-2 break-words text-sm text-subtext">{film.notes}</p>}
                {film.processing_error && <p className="mt-3 break-words text-sm text-red-700">{film.processing_error}</p>}
                {onAssociate && !film.game_id && <FilmGameAssociation games={games} onSave={(gameId) => onAssociate(film.id, gameId)} />}
                <div className="mt-auto flex flex-wrap items-center gap-3 border-t border-stroke pt-3 text-sm" style={{ marginTop: "1rem" }}>
                  <Link href={`/dashboard/film/${film.id}?team=${teamId}`} className="font-semibold text-accent hover:underline">{film.status === "ready" ? "Open game" : "View status"}<span aria-hidden="true"> →</span></Link>
                  <Link href={`/dashboard/film/${film.id}/review?team=${teamId}`} className="text-subtext hover:text-ink">Automatic stats & plays</Link>
                  {film.game_id && <Link href={`/dashboard/games/${film.game_id}/breakdown?team=${teamId}`} className="text-subtext hover:text-ink">Manual game possessions</Link>}
                  <button type="button" disabled={removing.has(film.id)} aria-label={`Remove ${film.title}`} aria-busy={removing.has(film.id)} aria-describedby={deleteErrors[film.id] ? `film-delete-error-${teamId}-${film.id}` : undefined} onClick={() => removeFilm(film.id)} className="ml-auto text-xs text-subtext hover:text-red-700 disabled:opacity-50">{removing.has(film.id) ? "Removing…" : "Remove"}</button>
                </div>
                {deleteErrors[film.id] && <p id={`film-delete-error-${teamId}-${film.id}`} role="alert" className="mt-3 break-words text-sm text-red-700">{deleteErrors[film.id]}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function FilmGameAssociation({ games, onSave }: { games: GameRecord[]; onSave: (gameId: number) => Promise<void> }) {
  const [value, setValue] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const pending = useRef(false);
  const gameId = selectedGameId(value, games);
  async function save() {
    if (pending.current || gameId === null) return;
    pending.current = true;
    setSaving(true);
    setMessage("");
    try { await onSave(gameId); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Unable to associate film. Refresh before retrying."); }
    finally { pending.current = false; setSaving(false); }
  }
  return <div className="mt-3 space-y-2">
    <GameSelector games={games} value={value} onChange={setValue} disabled={saving} />
    <button type="button" onClick={save} disabled={saving || gameId === null} className="text-sm text-accent disabled:opacity-50">{saving ? "Saving association…" : "Link existing film to game"}</button>
    {message && <p role="alert" className="text-sm text-red-700">{message}</p>}
  </div>;
}
