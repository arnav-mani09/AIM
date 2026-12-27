"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";

import { ClipRecord, fetchClip, fetchClipPlaybackUrl } from "@/lib/teamApi";
import { formatLocalDateTime } from "@/lib/dateTime";

export default function ClipDetailPage() {
  const params = useParams<{ clipId: string }>();
  const searchParams = useSearchParams();
  const teamId = searchParams.get("team");
  const clipId = Number(params.clipId);
  return <ClipDetailContent key={`${teamId}:${clipId}`} teamId={teamId} clipId={clipId} />;
}

function ClipDetailContent({ teamId, clipId }: { teamId: string | null; clipId: number }) {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [clip, setClip] = useState<ClipRecord | null>(null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [metadataAttempt, setMetadataAttempt] = useState(0);
  const [playbackAttempt, setPlaybackAttempt] = useState(0);
  const [videoLoading, setVideoLoading] = useState(true);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const playbackPosition = useRef<number | null>(null);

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
    let cancelled = false;
    fetchClip(token, Number(teamId), clipId)
      .then((data) => {
        if (!cancelled) {
          setClip(data);
          setError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load clip");
      });
    return () => {
      cancelled = true;
    };
  }, [token, teamId, clipId, metadataAttempt]);

  useEffect(() => {
    if (!token || !teamId) return;
    let cancelled = false;
    fetchClipPlaybackUrl(token, Number(teamId), clipId)
      .then(({ url }) => {
        if (!cancelled) setVideoUrl(url);
      })
      .catch(() => {
        if (!cancelled) setVideoUrl(null);
      })
      .finally(() => {
        if (!cancelled) setVideoLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, teamId, clipId, playbackAttempt]);

  const clipStart = clip?.source_start_second ?? 0;
  const clipEnd = clip?.source_end_second ?? null;
  const possessionContext = clip?.possession_context ?? [];

  const formatTimestamp = (value: number | null | undefined) => {
    if (value == null) return undefined;
    const minutes = Math.floor(value / 60);
    const seconds = value % 60;
    return `${minutes.toString().padStart(2, "0")}:${seconds.toString().padStart(2, "0")}`;
  };

  const rememberPlaybackPosition = () => {
    const position = videoRef.current?.currentTime;
    if (typeof position === "number" && Number.isFinite(position) && position >= 0) {
      playbackPosition.current = position;
    }
  };

  const handleLoaded = () => {
    const video = videoRef.current;
    if (!video) return;
    const duration = Number.isFinite(video.duration) && video.duration >= 0 ? video.duration : Infinity;
    const maximum = Math.min(clipEnd ?? Infinity, duration);
    if (maximum <= clipStart) {
      setVideoUrl(null);
      setVideoLoading(false);
      return;
    }
    const position = Math.max(clipStart, Math.min(playbackPosition.current ?? clipStart, maximum));
    playbackPosition.current = position;
    try {
      video.currentTime = position;
    } catch {
      requestAnimationFrame(() => {
        if (videoRef.current === video && video.readyState >= 1) {
          try {
            video.currentTime = position;
          } catch {
            setVideoUrl(null);
            setVideoLoading(false);
          }
        }
      });
    }
  };

  const handleTimeUpdate = () => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(video.currentTime)) return;
    if (clipEnd != null && video.currentTime >= clipEnd) {
      video.pause();
      video.currentTime = clipEnd;
    } else if (video.currentTime < clipStart) {
      video.currentTime = clipStart;
    }
    rememberPlaybackPosition();
  };

  const handlePlay = () => {
    const video = videoRef.current;
    if (video && (!Number.isFinite(video.currentTime) || video.currentTime < clipStart || (clipEnd != null && video.currentTime >= clipEnd))) {
      video.currentTime = clipStart;
    }
    rememberPlaybackPosition();
  };

  const retryPlayback = () => {
    rememberPlaybackPosition();
    setVideoUrl(null);
    setVideoLoading(true);
    setPlaybackAttempt((attempt) => attempt + 1);
  };

  if (!teamId) return null;

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-4xl flex-col gap-6 px-6 py-10">
      <Link href="/dashboard" className="text-sm text-subtext hover:text-ink">
        ← Back to dashboard
      </Link>
      {error ? (
        <div role="alert" className="space-y-3">
          <p className="text-red-500">{error}</p>
          <button type="button" className="btn-secondary" onClick={() => {
            setError(null);
            setMetadataAttempt((attempt) => attempt + 1);
          }}>
            Retry clip
          </button>
        </div>
      ) : clip ? (
        <section className="section-card space-y-4">
          <div>
            <h1 className="text-3xl font-semibold text-ink">{clip.title}</h1>
            <p className="text-sm text-subtext">
              Published {formatLocalDateTime(clip.uploaded_at)}
            </p>
          </div>
          {videoUrl && clip ? (
            <video
              key={`${clip.id}-${videoUrl}`}
              ref={videoRef}
              controls
              src={videoUrl}
              preload="auto"
              onLoadedMetadata={handleLoaded}
              onLoadedData={handleLoaded}
              onTimeUpdate={handleTimeUpdate}
              onPlay={handlePlay}
              onError={() => {
                rememberPlaybackPosition();
                setVideoUrl(null);
                setVideoLoading(false);
              }}
              className="w-full rounded-xl border border-stroke"
            />
          ) : videoLoading ? (
            <p role="status" className="text-sm text-subtext">Loading video…</p>
          ) : (
            <div role="alert" className="space-y-3">
              <p className="text-sm text-red-500">Video preview failed to load.</p>
              <button type="button" onClick={retryPlayback} className="btn-secondary">Retry video</button>
            </div>
          )}
          {clip.notes && <p className="text-subtext">{clip.notes}</p>}
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-2xl border border-stroke p-4">
              <p className="text-xs uppercase tracking-[0.3em] text-subtext">Recorded event context</p>
              <p className="mt-2 text-xs text-subtext">
                Counts describe linked recorded events, including any unreviewed entries — not ball touches or full-game statistics.
              </p>
              {clip.stats_summary ? (
                <>
                  <p className="mt-2 text-lg font-semibold text-ink">
                    {clip.stats_summary.total_possessions} linked recorded {clip.stats_summary.total_possessions === 1 ? "event" : "events"}
                  </p>
                  {clip.stats_summary.players.length > 0 ? (
                    <ul className="mt-3 space-y-1 text-sm text-subtext">
                      {clip.stats_summary.players.map((player) => (
                        <li key={player.player_id ?? `${player.team_id ?? player.team ?? "unknown"}:${player.player}:${player.jersey_number ?? ""}`} className="flex items-center justify-between gap-2">
                          <span>
                            {player.player}
                            {player.jersey_number ? ` · #${player.jersey_number}` : ""}
                            {player.team ? ` · ${player.team}` : ""}
                          </span>
                          <span className="font-semibold text-ink">{player.touches} {player.touches === 1 ? "event" : "events"}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-3 text-sm text-subtext">No player breakdown yet.</p>
                  )}
                </>
              ) : (
                <p className="mt-2 text-sm text-subtext">
                  No recorded events overlap this clip yet. Event timestamps must overlap the clip to appear here.
                </p>
              )}
            </div>
            <div className="rounded-2xl border border-stroke p-4">
              <p className="text-xs uppercase tracking-[0.3em] text-subtext">Linked recorded events</p>
              {possessionContext.length > 0 ? (
                <ul className="mt-3 space-y-3 text-sm">
                  {possessionContext.map((possession) => {
                    const startDisplay = formatTimestamp(possession.start_second) ?? "00:00";
                    const endDisplay = formatTimestamp(possession.end_second) ?? "??";
                    return (
                      <li key={possession.possession_id} className="rounded-xl border border-dashed border-stroke p-3">
                        <p className="font-semibold text-ink">{possession.label}</p>
                        {possession.review_status === "pending" && (
                          <span className="mt-1 inline-block rounded-full bg-tint px-2 py-0.5 text-xs text-subtext">Unreviewed</span>
                        )}
                        <p className="text-xs text-subtext">
                          {startDisplay} – {endDisplay}
                        </p>
                        {possession.outcome && <p className="text-subtext">{possession.outcome}</p>}
                        {possession.player && (
                          <p className="text-xs text-subtext">
                            {possession.player}
                            {possession.team ? ` • ${possession.team}` : ""}
                          </p>
                        )}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="mt-3 text-sm text-subtext">No recorded events linked to this clip yet.</p>
              )}
            </div>
          </div>
        </section>
      ) : (
        <p>Loading clip…</p>
      )}
    </main>
  );
}
