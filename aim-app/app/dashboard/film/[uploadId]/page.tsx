"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";

import {
  ClipRecord,
  createFilmSegment,
  fetchFilmSegments,
  fetchGameUpload,
  FilmSegment,
  GameUploadRecord,
  publishFilmSegment,
  fetchFilmPlaybackUrl,
  retryFilmProcessing,
} from "@/lib/teamApi";
import { formatLocalDateTime } from "@/lib/dateTime";
import { filmStatusLabel } from "@/lib/filmIntake";

type Params = {
  uploadId: string;
};

export default function FilmEditorPage() {
  const params = useParams<Params>();
  const searchParams = useSearchParams();
  const teamId = searchParams.get("team");
  const uploadId = Number(params.uploadId);

  return <FilmEditor key={JSON.stringify([teamId, uploadId])} teamId={teamId} uploadId={uploadId} />;
}

function FilmEditor({ teamId, uploadId }: { teamId: string | null; uploadId: number }) {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const accountTokenRef = useRef<string | null>(null);
  const [upload, setUpload] = useState<GameUploadRecord | null>(null);
  const [segments, setSegments] = useState<FilmSegment[]>([]);
  const [segmentsLoading, setSegmentsLoading] = useState(false);
  const [segmentsError, setSegmentsError] = useState<string | null>(null);
  const [segmentsRevision, setSegmentsRevision] = useState(0);
  const [publishError, setPublishError] = useState<string | null>(null);
  const [clips, setClips] = useState<ClipRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusLoading, setStatusLoading] = useState(false);
  const [statusRevision, setStatusRevision] = useState(0);
  const [retryingProcessing, setRetryingProcessing] = useState(false);
  const [processingRetryError, setProcessingRetryError] = useState<string | null>(null);
  const [duration, setDuration] = useState<number>(0);
  const [startValue, setStartValue] = useState<number>(0);
  const [endValue, setEndValue] = useState<number>(0);
  const [label, setLabel] = useState("");
  const [notes, setNotes] = useState("");
  const [formStatus, setFormStatus] = useState<"idle" | "loading" | "error" | "success">("idle");
  const [formMessage, setFormMessage] = useState("");
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [videoLoading, setVideoLoading] = useState(true);
  const [videoError, setVideoError] = useState(false);
  const [playbackAttempt, setPlaybackAttempt] = useState(0);
  const [previewBounds, setPreviewBounds] = useState<{ start: number; end: number } | null>(null);
  const [publishingIds, setPublishingIds] = useState<Set<number>>(new Set());
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const playbackPositionRef = useRef(0);
  const activeRef = useRef(false);
  const createPendingRef = useRef(false);
  const rangeInitializedRef = useRef(false);
  const segmentDraftRevisionRef = useRef(0);
  const mutationScope = JSON.stringify([token, teamId, uploadId]);
  const mutationScopeRef = useRef<object | null>(null);
  const createIntentRef = useRef<{ signature: string; requestId: string } | null>(null);
  const publishIntentsRef = useRef(new Map<string, string>());
  useLayoutEffect(() => {
    mutationScopeRef.current = {};
    createIntentRef.current = null;
    publishIntentsRef.current.clear();
    createPendingRef.current = false;
    publishPendingRef.current.clear();
    return () => { mutationScopeRef.current = null; };
  }, [mutationScope]);
  const publishPendingRef = useRef(new Set<number>());
  const processingRetryPendingRef = useRef(false);
  const statusLabel = upload?.status ?? "processing";
  const isReady = statusLabel === "ready";
  const rangeIsValid = Number.isSafeInteger(startValue) && Number.isSafeInteger(endValue)
    && startValue >= 0 && endValue > startValue && (duration === 0 || endValue <= duration);
  const isError = statusLabel === "error";
  const isProcessing = !isReady && !isError;

  const synchronizeAccount = useCallback(() => {
    const stored = window.localStorage.getItem("aim_access_token");
    if (accountTokenRef.current !== stored) {
      accountTokenRef.current = stored;
      mutationScopeRef.current = null;
      createIntentRef.current = null;
      publishIntentsRef.current.clear();
      createPendingRef.current = false;
      publishPendingRef.current.clear();
      setPublishingIds(new Set());
      setToken(stored);
      setUpload(null);
      setSegments([]);
      setClips([]);
      setVideoUrl(null);
      setLoading(true);
      setFormStatus("idle");
      setFormMessage("");
      setPublishError(null);
      processingRetryPendingRef.current = false;
      setRetryingProcessing(false);
      setProcessingRetryError(null);
      setError(null);
      setSegmentsError(null);
      setDuration(0);
      setStartValue(0);
      setEndValue(0);
      setLabel("");
      setNotes("");
      rangeInitializedRef.current = false;
      playbackPositionRef.current = 0;
      setPreviewBounds(null);
      segmentDraftRevisionRef.current += 1;
    }
    return stored !== null && stored === token;
  }, [token]);

  useLayoutEffect(() => { synchronizeAccount(); });

  useEffect(() => {
    activeRef.current = true;
    return () => {
      activeRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!teamId) {
      router.push("/dashboard");
      return;
    }
    if (typeof window === "undefined") return;
    const sync = () => {
      synchronizeAccount();
      if (!window.localStorage.getItem("aim_access_token")) router.push("/auth/login");
    };
    sync();
    window.addEventListener("storage", sync);
    window.addEventListener("focus", sync);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("focus", sync);
    };
  }, [router, teamId, synchronizeAccount]);

  useEffect(() => {
    if (!token || !teamId) {
      return;
    }
    let cancelled = false;
    let inFlight = false;
    let interval: ReturnType<typeof setInterval> | undefined;
    const load = async (initial: boolean) => {
      if (cancelled || inFlight) return;
      inFlight = true;
      setStatusLoading(true);
      try {
        const uploadData = await fetchGameUpload(token, Number(teamId), uploadId);
        if (cancelled) return;
        setUpload(uploadData);
        setError(null);
        if (uploadData.status !== "error") setProcessingRetryError(null);
        if (uploadData.status === "error" || uploadData.status === "ready") {
          clearInterval(interval);
          interval = undefined;
        } else if (interval === undefined) {
          interval = setInterval(() => void load(false), 5000);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load film");
        }
      } finally {
        inFlight = false;
        if (!cancelled) setStatusLoading(false);
        if (!cancelled && initial) setLoading(false);
      }
    };
    void load(true);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [token, teamId, uploadId, statusRevision]);

  useEffect(() => {
    if (!token || !teamId || !isReady) return;
    let cancelled = false;
    setSegmentsLoading(true);
    setSegmentsError(null);
    fetchFilmSegments(token, Number(teamId), uploadId)
      .then((loaded) => {
        if (!cancelled) setSegments((current) => {
          const combined = new Map(loaded.map((segment) => [segment.id, segment]));
          for (const segment of current) combined.set(segment.id, segment);
          return [...combined.values()].sort((first, second) => first.start_second - second.start_second);
        });
      })
      .catch((err) => {
        if (!cancelled) setSegmentsError(err instanceof Error ? err.message : "Failed to load segments");
      })
      .finally(() => {
        if (!cancelled) setSegmentsLoading(false);
      });
    return () => { cancelled = true; };
  }, [token, teamId, uploadId, isReady, segmentsRevision]);

  const playable = upload != null && ["processing", "ready"].includes(upload.status);
  const hasProxy = upload?.has_proxy ?? false;
  useEffect(() => {
    if (!token || !teamId || !playable) {
      setVideoUrl(null);
      return;
    }
    let cancelled = false;
    setVideoLoading(true);
    setVideoError(false);
    fetchFilmPlaybackUrl(token, Number(teamId), uploadId)
      .then(({ url }) => {
        if (!cancelled) setVideoUrl(url);
      })
      .catch(() => {
        if (!cancelled) setVideoError(true);
      })
      .finally(() => {
        if (!cancelled) setVideoLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, teamId, uploadId, playable, hasProxy, playbackAttempt]);

  const durationMinutes = useMemo(() => {
    if (!upload?.duration_seconds) return null;
    return (upload.duration_seconds / 60).toFixed(1);
  }, [upload]);

  const handleRetryProcessing = async () => {
    if (!activeRef.current || !synchronizeAccount()) return;
    if (!token || !teamId || !isError || processingRetryPendingRef.current) return;
    const submittedScope = mutationScopeRef.current;
    processingRetryPendingRef.current = true;
    setRetryingProcessing(true);
    setProcessingRetryError(null);
    try {
      const updated = await retryFilmProcessing(token, Number(teamId), uploadId);
      if (!activeRef.current || !synchronizeAccount() || mutationScopeRef.current !== submittedScope) return;
      setUpload(updated);
      setError(null);
    } catch (err) {
      if (activeRef.current && synchronizeAccount() && mutationScopeRef.current === submittedScope) {
        setProcessingRetryError(err instanceof Error ? err.message : "Could not confirm processing retry");
      }
    } finally {
      if (mutationScopeRef.current === submittedScope) processingRetryPendingRef.current = false;
      if (activeRef.current && mutationScopeRef.current === submittedScope) {
        setRetryingProcessing(false);
        setStatusRevision((revision) => revision + 1);
      }
    }
  };

  const handleMetadataLoaded = () => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(video.duration) || video.duration < 1) return;
    const total = Math.floor(video.duration);
    video.currentTime = Math.min(playbackPositionRef.current, video.duration);
    playbackPositionRef.current = video.currentTime;
    setDuration(total);
    if (!rangeInitializedRef.current) {
      rangeInitializedRef.current = true;
      setStartValue(0);
      setEndValue(total);
    }
  };

  const handleStartChange = (value: number) => {
    if (duration < 1 || !Number.isFinite(value) || endValue < 1) return;
    segmentDraftRevisionRef.current += 1;
    rangeInitializedRef.current = true;
    setStartValue(Math.max(0, Math.min(Math.floor(value), endValue - 1)));
  };

  const handleEndChange = (value: number) => {
    if (duration < 1 || !Number.isFinite(value) || startValue >= duration) return;
    segmentDraftRevisionRef.current += 1;
    rangeInitializedRef.current = true;
    setEndValue(Math.min(duration, Math.max(startValue + 1, Math.floor(value))));
  };

  const handleSetFromCurrent = (type: "start" | "end") => {
    const video = videoRef.current;
    if (!video || !isReady || duration < 1) return;
    const current = Math.floor(video.currentTime);
    if (type === "start") {
      handleStartChange(current);
    } else {
      handleEndChange(current);
    }
  };

  const formatTimestamp = (seconds: number) => {
    const mins = Math.floor(seconds / 60)
      .toString()
      .padStart(2, "0");
    const secs = Math.floor(seconds % 60)
      .toString()
      .padStart(2, "0");
    return `${mins}:${secs}`;
  };

  const handlePreviewSegment = (segment: FilmSegment) => {
    const video = videoRef.current;
    if (!video) return;
    const start = segment.start_second;
    const end = segment.end_second;
    setPreviewBounds({ start, end });
    video.currentTime = start;
    video.play().catch(() => {
      /* ignore autoplay block */
    });
  };

  const applySegmentToForm = (segment: FilmSegment) => {
    segmentDraftRevisionRef.current += 1;
    rangeInitializedRef.current = true;
    setStartValue(segment.start_second);
    setEndValue(segment.end_second);
    setLabel(segment.label ?? "");
    setNotes(segment.notes ?? "");
  };

  const handleCreateSegment = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!synchronizeAccount()) return;
    if (!token || !teamId || !activeRef.current || createPendingRef.current) return;
    if (!isReady || !rangeIsValid) {
      setFormStatus("error");
      setFormMessage("Choose a valid start and end time before saving.");
      return;
    }
    const submittedRevision = segmentDraftRevisionRef.current;
    const submittedScope = mutationScopeRef.current;
    const signature = JSON.stringify([mutationScope, submittedRevision, startValue, endValue, label, notes]);
    if (createIntentRef.current?.signature !== signature) {
      createIntentRef.current = { signature, requestId: window.crypto.randomUUID() };
    }
    const intent = createIntentRef.current;
    createPendingRef.current = true;
    setFormStatus("loading");
    setFormMessage("");
    try {
      const segment = await createFilmSegment(token, Number(teamId), uploadId, {
        start_second: startValue,
        end_second: endValue,
        label: label || undefined,
        notes: notes || undefined,
        client_request_id: intent.requestId,
      });
      if (!activeRef.current || !synchronizeAccount() || mutationScopeRef.current !== submittedScope) return;
      if (createIntentRef.current === intent) createIntentRef.current = null;
      setSegments((prev) => [...prev.filter((entry) => entry.id !== segment.id), segment]
        .sort((a, b) => a.start_second - b.start_second));
      const draftUnchanged = segmentDraftRevisionRef.current === submittedRevision;
      if (draftUnchanged) {
        setLabel("");
        setNotes("");
      }
      setFormStatus("success");
      setFormMessage(draftUnchanged ? "Segment saved." : "Segment saved. Your newer draft is still here.");
    } catch (err) {
      if (!activeRef.current || !synchronizeAccount() || mutationScopeRef.current !== submittedScope) return;
      setFormStatus("error");
      setFormMessage(`${err instanceof Error ? err.message : "Failed to save segment"} The save may have completed. Retry the unchanged draft to recover the same segment; editing starts a new save. Retry keys last only while this editor stays open.`);
    } finally {
      if (mutationScopeRef.current === submittedScope) createPendingRef.current = false;
    }
  };

  const handlePublish = async (segmentId: number) => {
    if (!synchronizeAccount()) return;
    if (!token || !teamId || !activeRef.current || publishPendingRef.current.has(segmentId)) return;
    const submittedScope = mutationScopeRef.current;
    const intentScope = JSON.stringify([mutationScope, segmentId]);
    const requestId = publishIntentsRef.current.get(intentScope) ?? window.crypto.randomUUID();
    publishIntentsRef.current.set(intentScope, requestId);
    publishPendingRef.current.add(segmentId);
    setPublishingIds(new Set(publishPendingRef.current));
    setPublishError(null);
    try {
      const clip = await publishFilmSegment(token, Number(teamId), uploadId, segmentId, requestId);
      if (!activeRef.current || !synchronizeAccount() || mutationScopeRef.current !== submittedScope) return;
      publishIntentsRef.current.delete(intentScope);
      setClips((prev) => [clip, ...prev.filter((entry) => entry.id !== clip.id)]);
    } catch (err) {
      if (!activeRef.current || !synchronizeAccount() || mutationScopeRef.current !== submittedScope) return;
      setPublishError(`${err instanceof Error ? err.message : "Failed to publish clip"} Publishing may have completed. Retry this segment to recover the same clip. Retry keys last only while this editor stays open.`);
    } finally {
      if (mutationScopeRef.current === submittedScope) {
        publishPendingRef.current.delete(segmentId);
        if (activeRef.current) setPublishingIds(new Set(publishPendingRef.current));
      }
    }
  };

  if (!teamId) {
    return null;
  }

  return (
    <main className="dashboard-page">
      <Link href={`/dashboard?tab=film&team=${teamId}`} className="w-fit text-sm font-medium text-subtext hover:text-ink">
        ← Film library
      </Link>
      {error && (
        <div role="alert" className="dashboard-empty space-y-3 text-red-700">
          <p>{error}{upload ? " Showing the last loaded film status." : ""}</p>
          <button type="button" className="btn-secondary" disabled={statusLoading} onClick={() => {
            setStatusLoading(true);
            setStatusRevision((revision) => revision + 1);
          }}>
            {statusLoading ? "Checking film status…" : "Retry film status"}
          </button>
        </div>
      )}
      {loading ? (
        <p role="status" className="dashboard-empty text-subtext">Loading film…</p>
      ) : upload ? (
        <>
          <section className="section-card">
            <p className="dashboard-eyebrow">Film workspace</p>
            <h1 className="break-words text-3xl font-semibold text-ink">{upload.title}</h1>
            <p className="mt-1 text-sm text-subtext">
              Uploaded {formatLocalDateTime(upload.uploaded_at)}
              {durationMinutes && ` • ${durationMinutes} min`}
            </p>
            {upload.notes && <p className="mt-2 text-subtext">{upload.notes}</p>}
            <span
              className={`mt-3 inline-flex rounded-full px-3 py-1 text-xs font-semibold ${
                isReady ? "bg-green-100 text-green-700" : isError ? "bg-red-100 text-red-600" : "bg-yellow-100 text-yellow-700"
              }`}
            >
              {filmStatusLabel(statusLabel)}
            </span>
            {isError && upload?.processing_error && (
              <p className="mt-2 text-xs text-red-600">{upload.processing_error}</p>
            )}
            {isError && (
              <div className="mt-4 space-y-2">
                <button type="button" className="btn-secondary" disabled={retryingProcessing || statusLoading} onClick={handleRetryProcessing}>
                  {retryingProcessing ? "Requesting processing…" : "Retry processing"}
                </button>
                <p className="text-sm text-subtext">When recovery is available, retry uses the stored film and keeps existing clips and stats without another upload.</p>
              </div>
            )}
            {processingRetryError && (
              <p role="alert" className="mt-2 text-sm text-red-700">{processingRetryError} Confirm the latest film status before trying again.</p>
            )}
            {isReady && (
              <Link
                href={`/dashboard/film/${uploadId}/review?team=${teamId}`}
                className="mt-4 flex w-fit rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white"
              >
                Review shots →
              </Link>
            )}
            <p className="mt-4 max-w-3xl text-sm text-subtext">
              Watch the film, preview suggested segments, or publish clips for your team. Manual segments are
              available after processing finishes. Shot review is optional.
            </p>
            {videoUrl && (
              <div className="mt-6 overflow-hidden rounded-xl bg-ink">
                <video
                  ref={videoRef}
                  controls
                  src={videoUrl}
                  className="max-h-[65vh] w-full"
                  onLoadedMetadata={handleMetadataLoaded}
                  onTimeUpdate={() => {
                    const position = videoRef.current?.currentTime;
                    if (position !== undefined && Number.isFinite(position) && position >= 0) {
                      playbackPositionRef.current = position;
                      if (previewBounds && position >= previewBounds.end) {
                        videoRef.current?.pause();
                        setPreviewBounds(null);
                      }
                    }
                  }}
                  onError={() => {
                    const position = videoRef.current?.currentTime;
                    if (position !== undefined && Number.isFinite(position) && position >= 0) {
                      playbackPositionRef.current = position;
                    }
                    setVideoUrl(null);
                    setVideoLoading(false);
                    setVideoError(true);
                  }}
                />
              </div>
            )}
            {playable && videoLoading && !videoUrl && (
              <p role="status" className="mt-6 text-sm text-subtext">Loading video…</p>
            )}
            {playable && videoError && (
              <div role="alert" className="mt-6 space-y-3">
                <p className="text-sm text-red-500">Video preview failed to load. Your film and segments have not been deleted.</p>
                <button type="button" className="btn-secondary" disabled={videoLoading} onClick={() => {
                  setVideoLoading(true);
                  setVideoError(false);
                  setPlaybackAttempt((attempt) => attempt + 1);
                }}>
                  Retry video
                </button>
              </div>
            )}
            {!playable && !isError && (
              <p role="status" className="mt-6 text-sm text-subtext">Video will be available after the film transfer finishes.</p>
            )}
          </section>

          <section className="section-card">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="dashboard-eyebrow">Find the moments that matter</p>
                <h2 className="text-xl font-semibold text-ink">Film segments</h2>
              </div>
              <span className="pill">
                {segmentsLoading ? "Loading segments…" : segmentsError && segments.length === 0
                  ? "Segments unavailable" : `${segments.length} segments`}
              </span>
            </div>
            {segmentsError && (
              <div className="mt-3 flex items-center gap-3">
                <p role="alert" className="text-sm text-red-700">{segmentsError}</p>
                <button
                  type="button"
                  onClick={() => setSegmentsRevision((value) => value + 1)}
                  disabled={segmentsLoading}
                  className="text-sm font-semibold text-accent"
                >
                  Retry segments
                </button>
              </div>
            )}
            {segmentsLoading && <p role="status" className="mt-3 text-sm text-subtext">Loading segments…</p>}
            {publishError && <p role="alert" className="mt-3 text-sm text-red-700">{publishError}</p>}
            {segments.length === 0 && !segmentsError && !segmentsLoading && (
              <p className="mt-3 text-sm text-subtext">{isReady ? "No segments yet. Create a segment below." : "We'll suggest cuts as soon as processing finishes."}</p>
            )}
            {segments.length > 0 && (
              <ul className="mt-4 space-y-3 text-sm">
                {segments.map((segment) => (
                  <li key={segment.id} className="rounded-2xl border border-stroke p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="font-semibold text-ink">
                          {segment.label ?? "Suggested segment"} ({formatTimestamp(segment.start_second)}–
                          {formatTimestamp(segment.end_second)})
                        </p>
                        {segment.notes && <p className="text-subtext">{segment.notes}</p>}
                      </div>
                      <div className="flex flex-wrap gap-2 text-xs">
                        <button
                          onClick={() => handlePreviewSegment(segment)}
                          className="rounded-full border border-stroke px-3 py-1 font-semibold text-ink"
                        >
                          Preview
                        </button>
                        <button
                          onClick={() => applySegmentToForm(segment)}
                          className="rounded-full border border-stroke px-3 py-1 font-semibold text-ink"
                        >
                          Load into form
                        </button>
                        <button
                          onClick={() => handlePublish(segment.id)}
                          disabled={publishingIds.has(segment.id)}
                          className="rounded-full bg-accent px-3 py-1 font-semibold text-white"
                        >
                          Publish clip
                        </button>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="section-card grid gap-6 md:grid-cols-2">
            <form onSubmit={handleCreateSegment} className="flex flex-col gap-3 rounded-2xl border border-stroke p-4 text-sm">
              <div>
                <p className="dashboard-eyebrow">Create a clip</p>
                <h2 className="font-semibold text-ink">Add segment</h2>
              </div>
              {!isReady && (
                <p className="text-xs text-subtext">
                  Segments will be editable after film processing finishes.
                </p>
              )}
              <div className="flex flex-col gap-2">
                <label htmlFor="segment-start" className="label-text">Start</label>
                <input
                  id="segment-start"
                  type="range"
                  min={0}
                  max={Math.max(duration, endValue)}
                  value={startValue}
                  onChange={(event) => handleStartChange(Number(event.target.value))}
                  disabled={!isReady || duration < 1}
                />
                <div className="flex items-center justify-between text-xs text-subtext">
                  <span>{formatTimestamp(startValue)}</span>
                  <button
                    type="button"
                    className="text-accent"
                    onClick={() => handleSetFromCurrent("start")}
                    disabled={!isReady || duration < 1}
                  >
                    Use current time
                  </button>
                </div>
              </div>
              <div className="flex flex-col gap-2">
                <label htmlFor="segment-end" className="label-text">End</label>
                <input
                  id="segment-end"
                  type="range"
                  min={startValue + 1}
                  max={Math.max(duration, endValue)}
                  value={endValue}
                  onChange={(event) => handleEndChange(Number(event.target.value))}
                  disabled={!isReady || duration < 1}
                />
                <div className="flex items-center justify-between text-xs text-subtext">
                  <span>{formatTimestamp(endValue)}</span>
                  <button
                    type="button"
                    className="text-accent"
                    onClick={() => handleSetFromCurrent("end")}
                    disabled={!isReady || duration < 1}
                  >
                    Use current time
                  </button>
                </div>
              </div>
              <label className="flex flex-col gap-1">
                Label
                <input
                  type="text"
                  value={label}
                  onChange={(event) => {
                    segmentDraftRevisionRef.current += 1;
                    setLabel(event.target.value);
                  }}
                  className="rounded-xl border border-stroke px-3 py-2 text-ink"
                  placeholder="e.g., Lane crunch-time floater"
                  disabled={!isReady}
                />
              </label>
              <label className="flex flex-col gap-1">
                Notes
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(event) => {
                    segmentDraftRevisionRef.current += 1;
                    setNotes(event.target.value);
                  }}
                  className="rounded-xl border border-stroke px-3 py-2 text-ink"
                  disabled={!isReady}
                />
              </label>
              <button
                type="submit"
                className="rounded-2xl bg-accent px-4 py-2 font-semibold text-white disabled:opacity-60"
                disabled={formStatus === "loading" || !isReady || !rangeIsValid}
              >
                {formStatus === "loading" ? "Saving…" : "Save segment"}
              </button>
              {formMessage && (
                <p className={`text-xs ${formStatus === "error" ? "text-red-500" : "text-green-600"}`}>
                  {formMessage}
                </p>
              )}
            </form>

            <div>
              <p className="dashboard-eyebrow">Ready for the team</p>
              <h2 className="font-semibold text-ink">Published clips</h2>
              {clips.length === 0 ? (
                <p className="mt-3 text-sm text-subtext">Publish a segment to send it to the team workspace.</p>
              ) : (
                <ul className="mt-3 space-y-3 text-sm">
                  {clips.map((clip) => (
                    <li key={clip.id} className="rounded-2xl border border-stroke p-4">
                      <p className="font-semibold text-ink">{clip.title}</p>
                      {clip.notes && <p className="text-subtext">{clip.notes}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

        </>
      ) : null}
    </main>
  );
}
