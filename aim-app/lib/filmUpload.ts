import {
  type GameUploadRecord,
  TeamApiError,
  abortFilmUpload,
  completeFilmUpload,
  fetchGameUpload,
  listFilmUploadParts,
  signFilmUploadParts,
  startFilmUpload,
} from "@/lib/teamApi";

// Film goes straight from the browser to Cloudflare R2 in fixed-size parts.
// The backend starts and completes the upload and signs each part; the file
// itself never passes through our servers.

const CONCURRENT_PARTS = 4;
const RETRY_DELAYS_MS = [1000, 3000, 9000];
const PART_IDLE_TIMEOUT_MS = 120_000;

export type FilmUploadSession = {
  uploadId: number;
  partSize: number;
  partCount: number;
};

export type FilmUploadOptions = {
  token: string;
  teamId: number;
  file: File;
  title: string;
  notes?: string | null;
  gameId?: number | null;
  clientRequestId?: string | null;
  /** Jersey color names, so AIM knows which team is yours. */
  valleyJersey?: string | null;
  opponentJersey?: string | null;
  /** Pass the session from a failed attempt to upload only the missing parts. */
  resume?: FilmUploadSession | null;
  onSession?: (session: FilmUploadSession) => void;
  onProgress?: (uploadedBytes: number, totalBytes: number) => void;
  signal?: AbortSignal;
};

export class FilmUploadError extends Error {
  constructor(message: string, public session: FilmUploadSession | null, public cancelled = false) {
    super(message);
    this.name = "FilmUploadError";
  }
}

export type FilmUploadCancellation =
  | { status: "cancelled"; uploadId: number | null }
  | { status: "received"; upload: GameUploadRecord };

async function startSession(options: FilmUploadOptions) {
  let started;
  try {
    started = await startFilmUpload(options.token, options.teamId, {
      title: options.title,
      notes: options.notes ?? null,
      game_id: options.gameId ?? null,
      filename: options.file.name,
      content_type: options.file.type || "video/mp4",
      size_bytes: options.file.size,
      client_request_id: options.clientRequestId ?? null,
      valley_jersey: options.valleyJersey ?? null,
      opponent_jersey: options.opponentJersey ?? null,
    }, options.signal);
  } catch (error) {
    if (options.clientRequestId && error instanceof TeamApiError && error.status === 409 &&
        error.message === "This film upload request was cancelled or deleted. Start a new upload to send this film again.") {
      throw new FilmUploadError(error.message, null, true);
    }
    throw error;
  }
  return {
    upload: started.upload,
    session: { uploadId: started.upload.id, partSize: started.part_size, partCount: started.part_count },
  };
}

function isReceived(upload: GameUploadRecord) {
  return ["processing", "ready", "error"].includes(upload.status);
}

function isMissingUpload(error: unknown) {
  return error instanceof TeamApiError && error.status === 404 && error.message === "Upload not found";
}

export async function cancelFilmUpload(
  options: Omit<FilmUploadOptions, "onProgress" | "signal">
): Promise<FilmUploadCancellation> {
  let session = options.resume ?? null;
  try {
    let upload: GameUploadRecord;
    if (!session) {
      if (!options.clientRequestId) throw new Error("Cannot reconcile this upload without its original request ID.");
      const started = await startSession(options);
      session = started.session;
      options.onSession?.(session);
      upload = started.upload;
    } else {
      try {
        upload = await fetchGameUpload(options.token, options.teamId, session.uploadId);
      } catch (error) {
        if (isMissingUpload(error)) {
          return { status: "cancelled", uploadId: session.uploadId };
        }
        throw error;
      }
    }
    if (isReceived(upload)) return { status: "received", upload };
    if (upload.status !== "uploading") throw new Error("This film is not an unfinished upload.");
    try {
      await abortFilmUpload(options.token, options.teamId, session.uploadId);
    } catch (error) {
      try {
        const current = await fetchGameUpload(options.token, options.teamId, session.uploadId);
        if (isReceived(current)) return { status: "received", upload: current };
      } catch (reconciliationError) {
        if (isMissingUpload(reconciliationError)) {
          return { status: "cancelled", uploadId: session.uploadId };
        }
      }
      throw error;
    }
    return { status: "cancelled", uploadId: session.uploadId };
  } catch (error) {
    if (error instanceof FilmUploadError) {
      if (error.cancelled) return { status: "cancelled", uploadId: session?.uploadId ?? null };
      throw error;
    }
    throw new FilmUploadError(error instanceof Error ? error.message : "Cancellation could not be confirmed.", session);
  }
}

export async function uploadFilm(options: FilmUploadOptions): Promise<GameUploadRecord> {
  const { token, teamId, file, signal } = options;
  let session = options.resume ?? null;
  let startedUpload: GameUploadRecord | undefined;
  try {
    throwIfAborted(signal);
    if (!session) {
      const started = await startSession(options);
      session = started.session;
      startedUpload = started.upload;
    }
    options.onSession?.(session);
    throwIfAborted(signal);

    const active = session;
    if (
      !Number.isSafeInteger(active.partSize) ||
      active.partSize <= 0 ||
      !Number.isSafeInteger(active.partCount) ||
      active.partCount <= 0 ||
      active.partCount !== Math.ceil(file.size / active.partSize)
    ) {
      throw new Error("Upload session does not match this file.");
    }
    {
      const upload = startedUpload ?? await fetchGameUpload(token, teamId, active.uploadId, signal);
      throwIfAborted(signal);
      if (upload.size_bytes != null && upload.size_bytes !== file.size) {
        throw new Error("Upload session does not match this file.");
      }
      if (isReceived(upload)) {
        options.onProgress?.(file.size, file.size);
        return upload;
      }
      if (upload.status !== "uploading") throw new Error("This upload cannot be resumed.");
    }
    const complete = () => completeFilmUpload(token, teamId, active.uploadId, signal);
    const loaded = new Map<number, number>();
    const confirmed = new Set<number>();
    let done;
    try {
      done = await listFilmUploadParts(token, teamId, active.uploadId, signal);
    } catch (error) {
      throwIfAborted(signal);
      if (!(error instanceof TeamApiError) || error.status !== 409) throw error;
      const upload = await fetchGameUpload(token, teamId, active.uploadId, signal);
      throwIfAborted(signal);
      if (upload.size_bytes != null && upload.size_bytes !== file.size) {
        throw new Error("Upload session does not match this file.");
      }
      if (isReceived(upload)) {
        options.onProgress?.(file.size, file.size);
        return upload;
      }
      if (upload.status !== "uploading" || error.message !== "Film bytes already received; complete the upload to reconcile its state.") {
        throw error;
      }
      const received = await complete();
      options.onProgress?.(file.size, file.size);
      return received;
    }
    throwIfAborted(signal);
    for (const part of done) {
      const partNumber = part.part_number;
      const expectedSize = Math.min(active.partSize, file.size - (partNumber - 1) * active.partSize);
      if (
        Number.isInteger(partNumber) &&
        partNumber >= 1 &&
        partNumber <= active.partCount &&
        part.size === expectedSize
      ) {
        loaded.set(partNumber, part.size);
        confirmed.add(partNumber);
      }
    }
    const reportProgress = () => {
      let total = 0;
      loaded.forEach((bytes) => (total += bytes));
      options.onProgress?.(total, file.size);
    };
    reportProgress();

    const remaining: number[] = [];
    for (let n = 1; n <= active.partCount; n += 1) {
      if (!loaded.has(n)) remaining.push(n);
    }

    // One failed part stops the others, so a resume starts from a settled state.
    const stop = new AbortController();
    const onOuterAbort = () => stop.abort();
    signal?.addEventListener("abort", onOuterAbort);
    if (signal?.aborted) stop.abort();
    const worker = async () => {
      for (let n = remaining.shift(); n !== undefined && !stop.signal.aborted; n = remaining.shift()) {
        const partNumber = n;
        const body = file.slice((partNumber - 1) * active.partSize, partNumber * active.partSize);
        let [signed] = await signFilmUploadParts(token, teamId, active.uploadId, [partNumber], stop.signal);
        await withRetries(stop.signal, async () => {
          await putPart(signed.url, body, stop.signal, (bytes) => {
            loaded.set(partNumber, bytes);
            reportProgress();
          });
        }, undefined, async (error) => {
          if (error instanceof PartUploadError && error.status === 403) {
            [signed] = await signFilmUploadParts(token, teamId, active.uploadId, [partNumber], stop.signal);
          }
        });
        confirmed.add(partNumber);
        loaded.set(partNumber, body.size);
        reportProgress();
      }
    };
    let failure: { error: unknown } | undefined;
    try {
      await Promise.all(
        Array.from({ length: Math.min(CONCURRENT_PARTS, remaining.length) }, () =>
          worker().catch((error) => {
            failure ??= { error };
            stop.abort();
          })
        )
      );
    } finally {
      signal?.removeEventListener("abort", onOuterAbort);
    }
    if (failure) throw failure.error;
    throwIfAborted(signal);
    if (confirmed.size !== active.partCount) throw new Error("Upload incomplete.");

    return await complete();
  } catch (error) {
    if (error instanceof FilmUploadError) throw error;
    const message = signal?.aborted
      ? "Upload paused."
      : error instanceof Error
        ? error.message
        : "Upload failed";
    throw new FilmUploadError(message, session);
  }
}

function throwIfAborted(signal: AbortSignal | undefined) {
  if (signal?.aborted) throw new Error("Upload paused.");
}

async function withRetries<Result>(
  signal: AbortSignal | undefined,
  attempt: () => Promise<Result>,
  shouldRetry: (error: unknown) => boolean = () => true,
  beforeRetry?: (error: unknown) => Promise<void>
): Promise<Result> {
  for (let i = 0; ; i += 1) {
    throwIfAborted(signal);
    try {
      return await attempt();
    } catch (error) {
      if (signal?.aborted || i >= RETRY_DELAYS_MS.length || !shouldRetry(error)) throw error;
      await new Promise<void>((resolve, reject) => {
        const abort = () => {
          clearTimeout(timer);
          reject(new Error("Upload paused."));
        };
        const timer = setTimeout(() => {
          signal?.removeEventListener("abort", abort);
          resolve();
        }, RETRY_DELAYS_MS[i]);
        signal?.addEventListener("abort", abort, { once: true });
      });
      throwIfAborted(signal);
      await beforeRetry?.(error);
    }
  }
}

class PartUploadError extends Error {
  constructor(public readonly status: number) {
    super(`Part upload failed (${status})`);
    this.name = "PartUploadError";
  }
}

function putPart(
  url: string,
  body: Blob,
  signal: AbortSignal | undefined,
  onProgress: (bytes: number) => void
): Promise<void> {
  // XHR rather than fetch: fetch can't report upload progress.
  return new Promise((resolve, reject) => {
    throwIfAborted(signal);
    const xhr = new XMLHttpRequest();
    let settled = false;
    let uploadedBytes = 0;
    let idleTimer: ReturnType<typeof setTimeout> | undefined;
    const finish = (error?: Error) => {
      if (settled) return;
      settled = true;
      clearTimeout(idleTimer);
      signal?.removeEventListener("abort", abort);
      if (error) reject(error);
      else resolve();
    };
    const abort = () => {
      finish(new Error("Upload paused."));
      xhr.abort();
    };
    const watchProgress = () => {
      clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        if (settled) return;
        finish(new Error("Part upload stalled. Check your connection and resume."));
        xhr.abort();
      }, PART_IDLE_TIMEOUT_MS);
    };
    xhr.open("PUT", url);
    xhr.upload.onprogress = (event) => {
      if (settled) return;
      if (event.loaded > uploadedBytes) {
        uploadedBytes = event.loaded;
        watchProgress();
      }
      onProgress(event.loaded);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) finish();
      else finish(new PartUploadError(xhr.status));
    };
    xhr.onerror = () => finish(new Error("Network error while uploading"));
    xhr.onabort = () => finish(new Error("Upload paused."));
    signal?.addEventListener("abort", abort);
    if (signal?.aborted) {
      abort();
      return;
    }
    watchProgress();
    try {
      xhr.send(body);
    } catch (error) {
      finish(error instanceof Error ? error : new Error("Unable to start part upload."));
      xhr.abort();
    }
  });
}
