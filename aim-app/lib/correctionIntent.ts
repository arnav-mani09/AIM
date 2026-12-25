export type CorrectionScope = { token: string; team: number; resource: string; operation: string };
export type CorrectionIntent<Payload> = { key: string; id: string; payload: Payload };

const unavailable = "Safe correction persistence is unavailable. No change was sent. Enable session storage and secure browser crypto, then retry in this tab. Do not clear storage to retry an uncertain save; inspect saved data first.";

async function scopeKey(scope: CorrectionScope): Promise<string> {
  try {
    const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify([
      scope.token, scope.team, scope.resource, scope.operation,
    ])));
    return `aim:correction:v1:${Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
  } catch {
    throw new Error(unavailable);
  }
}

function storage(): Storage {
  try {
    return window.sessionStorage;
  } catch {
    throw new Error(unavailable);
  }
}

export async function prepareCorrection<Payload>(scope: CorrectionScope, payload: Payload): Promise<CorrectionIntent<Payload>> {
  const key = await scopeKey(scope);
  try {
    const store = storage();
    const existing = store.getItem(key);
    if (existing !== null) {
      const intent = JSON.parse(existing);
      if (intent.key !== key || typeof intent.id !== "string" || !intent.id || !("payload" in intent)) throw new Error(unavailable);
      store.setItem(key, existing);
      if (store.getItem(key) !== existing) throw new Error(unavailable);
      return intent;
    }
    const intent = { key, id: globalThis.crypto.randomUUID(), payload };
    const encoded = JSON.stringify(intent);
    store.setItem(key, encoded);
    if (store.getItem(key) !== encoded) throw new Error(unavailable);
    return JSON.parse(encoded);
  } catch {
    throw new Error(unavailable);
  }
}

export function confirmCorrection<Payload>(intent: CorrectionIntent<Payload>): void {
  try {
    const store = storage();
    const existing = store.getItem(intent.key);
    if (existing && JSON.parse(existing).id === intent.id) {
      store.removeItem(intent.key);
      if (store.getItem(intent.key) !== null) throw new Error(unavailable);
    }
  } catch {
    throw new Error("Save confirmed, but its retry identity could not be cleared. Inspect saved data before abandoning this intent; do not submit it as a new event.");
  }
}

export async function abandonCorrection(scope: CorrectionScope): Promise<void> {
  const key = await scopeKey(scope);
  try {
    const store = storage();
    store.removeItem(key);
    if (store.getItem(key) !== null) throw new Error(unavailable);
  } catch {
    throw new Error(unavailable);
  }
}
