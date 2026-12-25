"use client";
import { prepareCorrection, confirmCorrection, abandonCorrection } from "@/lib/correctionIntent";

import { FormEvent, useEffect, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";

import {
  GameRecord,
  PlayerRecord,
  PossessionPayload,
  PossessionRecord,
  ShotChartRecord,
  ShotZone,
  canManageRoster,
  createPlayer,
  createPossession,
  deletePossession,
  fetchGame,
  fetchPlayers,
  fetchPossessions,
  fetchShotChart,
  fetchTeams,
  updatePossession,
  fetchFilmPlaybackUrl,
} from "@/lib/teamApi";
import { formatLocalDateTime } from "@/lib/dateTime";
import { CourtDiagram } from "@/components/CourtDiagram";
import { ShotChart } from "@/components/ShotChart";
import { LinkedGameFilmStats } from "@/components/GameFilmStats";

type Params = {
  gameId: string;
};

const ZONE_TITLES: Record<ShotZone, string> = {
  restricted_area: "Restricted area",
  paint: "Paint",
  mid_range_left: "Mid-range (L)",
  mid_range_right: "Mid-range (R)",
  corner_three_left: "Corner 3 (L)",
  corner_three_right: "Corner 3 (R)",
  wing_three_left: "Wing 3 (L)",
  wing_three_right: "Wing 3 (R)",
  top_of_key_three: "Top of key 3",
};

const THREE_POINT_ZONES = new Set<ShotZone>([
  "corner_three_left",
  "corner_three_right",
  "wing_three_left",
  "wing_three_right",
  "top_of_key_three",
]);

export default function GameBreakdownPage() {
  const params = useParams<Params>();
  const searchParams = useSearchParams();
  const teamId = searchParams.get("team");
  return <GameBreakdown key={`${teamId}:${params.gameId}`} teamId={teamId} gameId={Number(params.gameId)} />;
}

function GameBreakdown({ teamId, gameId }: { teamId: string | null; gameId: number }) {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const [token, setToken] = useState<string | null>(null);
  const [game, setGame] = useState<GameRecord | null>(null);
  const [players, setPlayers] = useState<PlayerRecord[]>([]);
  const [possessions, setPossessions] = useState<PossessionRecord[]>([]);
  const [shotChart, setShotChart] = useState<ShotChartRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const refreshRevision = useRef(0);

  const [selectedZone, setSelectedZone] = useState<ShotZone | null>(null);
  const [selectedPlayerId, setSelectedPlayerId] = useState<number | "">("");
  const [made, setMade] = useState<"made" | "missed">("made");
  const [value, setValue] = useState<number | null>(2);
  const [valueChosen, setValueChosen] = useState(false);
  const [videoSecond, setVideoSecond] = useState<number | null>(null);
  const [notes, setNotes] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [formStatus, setFormStatus] = useState<"idle" | "loading" | "error">("idle");
  const [formMessage, setFormMessage] = useState("");
  const possessionSaveLock = useRef(false);
  const draftRevision = useRef(0);
  const correctionVersion = useRef(0);
  useEffect(() => {
    correctionVersion.current += 1;
    return () => { correctionVersion.current += 1; };
  }, [token, teamId, gameId]);

  const [newPlayerName, setNewPlayerName] = useState("");
  const [newPlayerJersey, setNewPlayerJersey] = useState("");
  const [rosterAccess, setRosterAccess] = useState<"loading" | "manage" | "read-only" | "unavailable">("loading");
  const [playerSaving, setPlayerSaving] = useState(false);
  const [playerError, setPlayerError] = useState<string | null>(null);
  const playerSaveLock = useRef(false);

  useEffect(() => {
    if (!token || !teamId) return;
    let active = true;
    fetchTeams(token)
      .then((memberships) => {
        if (!active) return;
        const membership = memberships.find((entry) => entry.team.id === Number(teamId));
        setRosterAccess(canManageRoster(membership) ? "manage" : "read-only");
      })
      .catch(() => { if (active) setRosterAccess("unavailable"); });
    return () => { active = false; };
  }, [token, teamId]);

  useEffect(() => {
    if (!teamId) {
      router.push("/dashboard");
      return;
    }
    if (typeof window === "undefined") return;
    const stored = window.localStorage.getItem("aim_access_token");
    if (!stored) {
      router.push("/auth/login");
      return;
    }
    setToken(stored);
  }, [router, teamId]);

  useEffect(() => {
    if (!token || !teamId) return;
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([
      fetchGame(token, Number(teamId), gameId),
      fetchPlayers(token, Number(teamId)),
      fetchPossessions(token, Number(teamId), gameId, { shotOnly: true }),
      fetchShotChart(token, Number(teamId), gameId),
    ])
      .then(([gameData, playersData, possessionsData, chartData]) => {
        if (!active) return;
        setGame(gameData);
        setPlayers(playersData);
        setPossessions(possessionsData);
        setShotChart(chartData);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load game breakdown");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => {
      active = false;
      refreshRevision.current += 1;
    };
  }, [token, teamId, gameId, loadAttempt]);

  const refresh = async () => {
    if (!token || !teamId) return;
    const revision = ++refreshRevision.current;
    setRefreshing(true);
    setRefreshError(null);
    try {
      const [possessionsData, chartData] = await Promise.all([
        fetchPossessions(token, Number(teamId), gameId, { shotOnly: true }),
        fetchShotChart(token, Number(teamId), gameId),
      ]);
      if (revision !== refreshRevision.current) return;
      setPossessions(possessionsData);
      setShotChart(chartData);
    } catch {
      if (revision === refreshRevision.current) {
        setRefreshError("Could not refresh shots. Your last saved changes may not appear yet.");
      }
    } finally {
      if (revision === refreshRevision.current) setRefreshing(false);
    }
  };

  const resetForm = () => {
    draftRevision.current += 1;
    setSelectedZone(null);
    setSelectedPlayerId("");
    setMade("made");
    setValue(2);
    setValueChosen(false);
    setVideoSecond(null);
    setNotes("");
    setEditingId(null);
  };

  const handleSelectZone = (zone: ShotZone) => {
    draftRevision.current += 1;
    setSelectedZone(zone);
    setValue(THREE_POINT_ZONES.has(zone) ? 3 : 2);
    setValueChosen(true);
  };

  const handleUseCurrentTime = () => {
    const video = videoRef.current;
    if (!video) return;
    draftRevision.current += 1;
    setVideoSecond(Math.floor(video.currentTime));
  };

  const handleEdit = (possession: PossessionRecord) => {
    draftRevision.current += 1;
    setEditingId(possession.id);
    setSelectedZone((possession.shot_zone as ShotZone) ?? null);
    setSelectedPlayerId(possession.player_id ?? "");
    setMade(possession.shot_made ? "made" : "missed");
    setValue(possession.shot_value ?? null);
    setValueChosen(false);
    setVideoSecond(possession.video_start_second ?? null);
    setNotes(possession.outcome ?? "");
  };

  const handleDelete = async (possessionId: number) => {
    if (!token || !teamId) return;
    try {
      await deletePossession(token, Number(teamId), gameId, possessionId);
      refresh();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to delete shot");
    }
  };

  const handleAddPlayer = async () => {
    if (!token || !teamId || rosterAccess !== "manage" || playerSaveLock.current) return;
    const payload = { name: newPlayerName.trim(), jersey_number: newPlayerJersey.trim() };
    if (!payload.name || !payload.jersey_number) {
      setPlayerError("Enter a player name and jersey number.");
      return;
    }
    const existing = players.find((player) => player.jersey_number === payload.jersey_number);
    if (existing) {
      if (existing.name === payload.name) {
        draftRevision.current += 1;
        setSelectedPlayerId(existing.id);
        setNewPlayerName("");
        setNewPlayerJersey("");
        setPlayerError(null);
      } else {
        setPlayerError("That jersey number is already on this roster. Edit the existing player in Team Spaces.");
      }
      return;
    }
    playerSaveLock.current = true;
    setPlayerSaving(true);
    setPlayerError(null);
    try {
      const player = await createPlayer(token, Number(teamId), payload);
      setPlayers((prev) => [...prev.filter((entry) => entry.id !== player.id), player]);
      draftRevision.current += 1;
      setSelectedPlayerId(player.id);
      setNewPlayerName("");
      setNewPlayerJersey("");
    } catch (err) {
      setPlayerError(err instanceof Error ? err.message : "Failed to add player. Your entries are still here.");
    } finally {
      playerSaveLock.current = false;
      setPlayerSaving(false);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (possessionSaveLock.current) return;
    if (!token || !teamId || (!editingId && !selectedZone)) {
      setFormStatus("error");
      setFormMessage("Tap a zone on the court diagram first.");
      return;
    }
    if (!editingId && selectedPlayerId === "") {
      setFormStatus("error");
      setFormMessage("Select who took the shot — shots need a player to show up in the team chart.");
      return;
    }
    possessionSaveLock.current = true;
    const submittedScope = correctionVersion.current;
    const submittedRevision = draftRevision.current;
    setFormStatus("loading");
    setFormMessage("");
    const payload: PossessionPayload = {
      player_id: selectedPlayerId === "" ? undefined : selectedPlayerId,
      shot_made: made === "made",
      shot_zone: selectedZone ?? undefined,
      ...((!editingId || valueChosen) && (value === 2 || value === 3) ? { shot_value: value } : {}),
      video_start_second: videoSecond ?? undefined,
      outcome: notes || undefined,
    };
    try {
      if (editingId) {
        await updatePossession(token, Number(teamId), gameId, editingId, payload);
      } else {
        const intent = await prepareCorrection({ token, team: Number(teamId), resource: `game:${gameId}`, operation: "possession" }, payload);
        if (submittedScope !== correctionVersion.current) return;
        if (JSON.stringify(intent.payload) !== JSON.stringify(payload)) {
          throw new Error("An unresolved shot has different saved values. Restore the original draft to retry, or inspect saved shots and explicitly abandon the unresolved addition before saving a new draft.");
        }
        await createPossession(token, Number(teamId), gameId, { ...intent.payload, client_request_id: intent.id });
        if (submittedScope !== correctionVersion.current) return;
        confirmCorrection(intent);
      }
      if (submittedScope !== correctionVersion.current) return;
      if (draftRevision.current === submittedRevision) resetForm();
      setFormStatus("idle");
      refresh();
    } catch (err) {
      if (submittedScope !== correctionVersion.current) return;
      if (draftRevision.current === submittedRevision) {
        setFormStatus("error");
        setFormMessage(err instanceof Error ? err.message : "Failed to save shot");
      } else {
        setFormStatus("idle");
      }
    } finally {
      if (submittedScope === correctionVersion.current) possessionSaveLock.current = false;
    }
  };

  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [videoState, setVideoState] = useState<"loading" | "ready" | "error">("loading");
  const [playbackAttempt, setPlaybackAttempt] = useState(0);
  const primaryUploadId = game?.primary_upload_id ?? null;
  useEffect(() => {
    if (!token || !teamId || !primaryUploadId) {
      setVideoUrl(null);
      return;
    }
    let cancelled = false;
    setVideoState("loading");
    fetchFilmPlaybackUrl(token, Number(teamId), primaryUploadId)
      .then(({ url }) => {
        if (!cancelled) {
          setVideoUrl(url);
          setVideoState("ready");
        }
      })
      .catch(() => {
        if (!cancelled) setVideoState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [token, teamId, primaryUploadId, playbackAttempt]);

  if (!teamId) return null;

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-5xl flex-col gap-6 px-6 py-10">
      <Link href={`/dashboard?tab=games`} className="text-sm text-subtext hover:text-ink">
        ← Back to games
      </Link>

      <section className="section-card space-y-3">
        <h2 className="text-xl font-semibold text-ink">Manual game possessions</h2>
        <p className="text-sm text-subtext">This chart shows only manually recorded game possessions. Automatic film shots are reviewed separately below, even when this chart is empty. Manual edits here do not change film review, season or scouting stats.</p>
        <LinkedGameFilmStats token={token} teamId={Number(teamId)} gameId={gameId} />
      </section>

      {loading ? (
        <p role="status">Loading game breakdown…</p>
      ) : error ? (
        <div role="alert" className="space-y-3 text-red-700">
          <p>{error}</p>
          <button type="button" onClick={() => {
            setLoading(true);
            setError(null);
            setLoadAttempt((attempt) => attempt + 1);
          }} className="btn-secondary">Retry game breakdown</button>
        </div>
      ) : game ? (
        <>
          {refreshError && (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              <p>{refreshError}</p>
              <button type="button" onClick={() => { void refresh(); }} disabled={refreshing} className="mt-2 font-semibold underline">
                Retry loading shots
              </button>
            </div>
          )}
          {refreshing && <p role="status" className="text-sm text-subtext">Refreshing shots…</p>}
          <section className="section-card">
            <h1 className="text-3xl font-semibold text-ink">{game.matchup}</h1>
            <p className="mt-1 text-sm text-subtext">{formatLocalDateTime(game.scheduled_at)}</p>

            {!primaryUploadId ? (
              <p className="mt-6 text-sm text-subtext">No film linked to this game yet — you can still log shots.</p>
            ) : videoState === "loading" ? (
              <p role="status" className="mt-6 text-sm text-subtext">Loading video…</p>
            ) : videoState === "error" ? (
              <div role="alert" className="mt-6 text-sm text-red-700">
                <p>Video preview could not load. Your linked film and shots have not been deleted.</p>
                <button type="button" onClick={() => {
                  setVideoState("loading");
                  setPlaybackAttempt((attempt) => attempt + 1);
                }} className="mt-2 font-semibold underline">Retry video</button>
              </div>
            ) : videoUrl ? (
              <video ref={videoRef} controls src={videoUrl} onError={() => setVideoState("error")} className="mt-6 w-full rounded-xl border border-stroke" />
            ) : null}

            <div className="mt-6">
              <p className="label-text">Tap a zone to log a shot</p>
              <div className="mt-3 max-w-md">
                <CourtDiagram mode="select" selectedZone={selectedZone} onSelectZone={handleSelectZone} />
              </div>
            </div>
          </section>

          <section className="section-card">
            <p className="label-text">{editingId ? "Edit shot" : "Log shot"}</p>
            <p className="text-sm text-subtext">Unconfirmed additions retain their original values across reloads. Draft edits do not silently start a new event.</p>
            <button disabled={formStatus === "loading"} onClick={async () => {
              if (!token || !teamId || possessionSaveLock.current || !window.confirm("Warning: this shot may already be saved. Inspect saved shots first. Abandon the unresolved addition and allow a genuinely new event? This can create duplicates.")) return;
              possessionSaveLock.current = true;
              try {
                await abandonCorrection({ token, team: Number(teamId), resource: `game:${gameId}`, operation: "possession" });
                setFormMessage("Unresolved addition abandoned. The next save starts a new event.");
              } catch (err) { setFormMessage(err instanceof Error ? err.message : "Could not abandon addition."); }
              finally { possessionSaveLock.current = false; }
            }}>Abandon unresolved addition / start new event (duplicate risk)</button>
            <form onSubmit={handleSubmit} className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="flex flex-col gap-2 text-sm">
                <span>Zone</span>
                <p className="rounded-xl border border-stroke px-3 py-2 text-ink">
                  {selectedZone ? ZONE_TITLES[selectedZone] : "Tap the court diagram above"}
                </p>
              </div>

              <label className="flex flex-col gap-2 text-sm">
                Player
                <div className="flex gap-2">
                  <select
                    value={selectedPlayerId}
                    onChange={(event) => {
                      draftRevision.current += 1;
                      setSelectedPlayerId(event.target.value === "" ? "" : Number(event.target.value));
                    }}
                    className="w-full rounded-xl border border-stroke px-3 py-2 text-ink"
                  >
                    <option value="">Select player…</option>
                    {players.map((player) => (
                      <option key={player.id} value={player.id}>
                        #{player.jersey_number} {player.name}
                      </option>
                    ))}
                  </select>
                </div>
              </label>

              <div className="flex flex-col gap-2 text-sm">
                <span>Result</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => { draftRevision.current += 1; setMade("made"); }}
                    className={`flex-1 rounded-xl border px-3 py-2 font-semibold ${
                      made === "made" ? "border-accent bg-accent text-white" : "border-stroke text-ink"
                    }`}
                  >
                    Made
                  </button>
                  <button
                    type="button"
                    onClick={() => { draftRevision.current += 1; setMade("missed"); }}
                    className={`flex-1 rounded-xl border px-3 py-2 font-semibold ${
                      made === "missed" ? "border-accent bg-accent text-white" : "border-stroke text-ink"
                    }`}
                  >
                    Missed
                  </button>
                </div>
              </div>

              <div className="flex flex-col gap-2 text-sm">
                <span>Shot value</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => { draftRevision.current += 1; setValue(2); setValueChosen(true); }}
                    className={`flex-1 rounded-xl border px-3 py-2 font-semibold ${
                      value === 2 ? "border-accent bg-accent text-white" : "border-stroke text-ink"
                    }`}
                  >
                    2 pt
                  </button>
                  <button
                    type="button"
                    onClick={() => { draftRevision.current += 1; setValue(3); setValueChosen(true); }}
                    className={`flex-1 rounded-xl border px-3 py-2 font-semibold ${
                      value === 3 ? "border-accent bg-accent text-white" : "border-stroke text-ink"
                    }`}
                  >
                    3 pt
                  </button>
                </div>
                {value !== 2 && value !== 3 && (
                  <p className="text-xs text-subtext">
                    {value === null ? "Unknown shot value." : `Unsupported shot value (${value}).`}{" "}
                    Preserved unless you choose 2 pt, 3 pt, or a court zone.
                  </p>
                )}
              </div>

              <label className="flex flex-col gap-2 text-sm">
                Notes
                <input
                  type="text"
                  value={notes}
                  onChange={(event) => { draftRevision.current += 1; setNotes(event.target.value); }}
                  className="rounded-xl border border-stroke px-3 py-2 text-ink"
                  placeholder="e.g., catch-and-shoot off screen"
                />
              </label>

              <div className="flex flex-col gap-2 text-sm">
                <span>Video timestamp</span>
                <div className="flex items-center gap-3">
                  <span className="text-subtext">{videoSecond ?? "—"}</span>
                  <button
                    type="button"
                    onClick={handleUseCurrentTime}
                    disabled={!videoUrl}
                    className="rounded-full border border-stroke px-3 py-1 text-xs font-semibold text-ink disabled:opacity-50"
                  >
                    Use current video time
                  </button>
                </div>
              </div>

              <div className="md:col-span-2 flex items-center gap-3">
                <button
                  type="submit"
                  className="rounded-2xl bg-accent px-4 py-2 font-semibold text-white disabled:opacity-60"
                  disabled={formStatus === "loading"}
                >
                  {formStatus === "loading" ? "Saving…" : editingId ? "Save changes" : "Log shot"}
                </button>
                {editingId && (
                  <button type="button" onClick={resetForm} className="text-sm text-subtext hover:text-ink">
                    Cancel edit
                  </button>
                )}
                {formMessage && <p className="text-sm text-red-500">{formMessage}</p>}
              </div>
            </form>

            <div className="mt-6 rounded-2xl border border-dashed border-stroke p-4 text-sm">
              <p className="text-xs uppercase tracking-[0.3em] text-subtext">Team roster</p>
              <p className="mt-2 text-subtext">
                Roster setup is optional for film uploads. Logging a player-specific shot here requires a roster player;
                roster entries do not identify players in video or verify statistics.
              </p>
              {rosterAccess === "manage" ? <fieldset disabled={playerSaving} className="mt-3 flex flex-wrap gap-2">
                <input
                  type="text"
                  aria-label="Player name"
                  maxLength={100}
                  value={newPlayerName}
                  onChange={(event) => setNewPlayerName(event.target.value)}
                  placeholder="Name"
                  className="rounded-xl border border-stroke px-3 py-2 text-ink"
                />
                <input
                  type="text"
                  aria-label="Jersey number"
                  maxLength={10}
                  value={newPlayerJersey}
                  onChange={(event) => setNewPlayerJersey(event.target.value)}
                  placeholder="Jersey #"
                  className="w-24 rounded-xl border border-stroke px-3 py-2 text-ink"
                />
                <button
                  type="button"
                  onClick={handleAddPlayer}
                  className="rounded-xl border border-stroke px-3 py-2 font-semibold text-ink hover:bg-tint"
                >
                  {playerSaving ? "Saving…" : "Add player"}
                </button>
              </fieldset> : <p className="mt-3 text-subtext" role="status">
                {rosterAccess === "loading" ? "Checking roster permissions…" : rosterAccess === "unavailable"
                  ? "Unable to verify roster permissions. You can still use existing players and statistics. Visit Team Spaces to check your membership."
                  : "Roster is read-only here. You can log shots for existing players. Ask a team owner, coach, or admin to manage players in Team Spaces."}
              </p>}
              {playerError && <p role="alert" className="mt-2 text-red-700">{playerError}</p>}
              <Link href="/dashboard?tab=teams" className="mt-3 inline-block underline">Manage roster in Team Spaces</Link>
            </div>
          </section>

          <section className="grid gap-6 md:grid-cols-2">
            <div className="section-card">
              <p className="label-text">Logged shots ({possessions.length})</p>
              {possessions.length === 0 ? (
                <p className="mt-3 text-sm text-subtext">No manual shots logged yet. For automatic shots, open a linked film’s automatic stats above.</p>
              ) : (
                <ul className="mt-4 space-y-3 text-sm">
                  {possessions.map((possession) => (
                    <li key={possession.id} className="rounded-2xl border border-stroke p-4">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <p className="font-semibold text-ink">
                            {possession.player_name ?? "Unassigned"} —{" "}
                            {possession.shot_made ? "Made" : "Missed"}{" "}
                            {possession.shot_value === 2 || possession.shot_value === 3
                              ? `${possession.shot_value}pt`
                              : possession.shot_value == null ? "Unknown shot value" : `Unsupported shot value (${possession.shot_value})`}
                          </p>
                          <p className="text-xs text-subtext">
                            {possession.shot_zone ? ZONE_TITLES[possession.shot_zone] : ""}
                            {possession.outcome ? ` • ${possession.outcome}` : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-2 text-xs">
                          <button onClick={() => handleEdit(possession)} className="text-accent hover:underline">
                            Edit
                          </button>
                          <button
                            onClick={() => handleDelete(possession.id)}
                            className="text-red-500 hover:underline"
                          >
                            Delete
                          </button>
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {shotChart && <ShotChart data={shotChart} />}
          </section>
        </>
      ) : null}
    </main>
  );
}
