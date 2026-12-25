const REQUEST_TIMEOUT_MS = 30_000;

export async function coachRequest<T>(
  url: string,
  options: RequestInit,
  failureMessage: string,
): Promise<T> {
  const controller = new AbortController();
  const callerSignal = options.signal;
  let timedOut = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const cancelled = new Promise<never>((_, reject) => {
    const abort = () => reject(new DOMException("Request cancelled", "AbortError"));
    controller.signal.addEventListener("abort", abort, { once: true });
  });
  const onAbort = () => controller.abort();
  callerSignal?.addEventListener("abort", onAbort, { once: true });
  if (callerSignal?.aborted) controller.abort();
  else timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, REQUEST_TIMEOUT_MS);

  try {
    return await Promise.race([
      cancelled,
      (async () => {
        if (controller.signal.aborted) throw new DOMException("Request cancelled", "AbortError");
        let response: Response;
        try {
          response = await fetch(url, { ...options, signal: controller.signal });
        } catch (error) {
          if (controller.signal.aborted) throw error;
          throw new Error("Can't reach AIM right now. Check your connection and try again.");
        }
        if (!response.ok) {
          const detail = await response.json().catch(() => ({}));
          throw new Error(typeof detail?.detail === "string" ? detail.detail : failureMessage);
        }
        try {
          return await response.json() as T;
        } catch (error) {
          if (controller.signal.aborted) throw error;
          throw new Error(failureMessage);
        }
      })(),
    ]);
  } catch (error) {
    if (timedOut) throw new Error("AIM took too long to respond. Try again when you're ready.");
    throw error;
  } finally {
    clearTimeout(timer);
    callerSignal?.removeEventListener("abort", onAbort);
  }
}
