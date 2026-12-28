const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const ts = require("typescript");

const filename = path.join(__dirname, "../lib/filmUpload.ts");
const source = fs.readFileSync(filename, "utf8");
const output = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;

class TeamApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

function harness(overrides = {}) {
  const calls = { start: [], fetch: [], list: [], sign: [], complete: [], abort: [], put: [] };
  const upload = { id: 7, status: "uploading", size_bytes: 8 };
  const wrap = (name, implementation) => async (...args) => {
    calls[name].push(args);
    return await (overrides[name] || implementation)(...args);
  };
  let api = {
    TeamApiError,
    startFilmUpload: wrap("start", () => ({ upload, part_size: 4, part_count: 2 })),
    fetchGameUpload: wrap("fetch", () => upload),
    listFilmUploadParts: wrap("list", () => []),
    signFilmUploadParts: wrap("sign", (token, team, id, parts) => parts.map((part_number) => ({
      part_number, url: `https://synthetic.invalid/part/${part_number}`,
    }))),
    completeFilmUpload: wrap("complete", () => ({ ...upload, status: "processing" })),
    abortFilmUpload: wrap("abort", () => undefined),
  };
  let active = 0;
  let maximumActive = 0;
  let aborts = 0;
  class FakeXHR {
    upload = {};
    open(method, url) { this.method = method; this.url = url; }
    send(body) {
      this.body = body;
      this.active = true;
      active += 1;
      maximumActive = Math.max(active, maximumActive);
      calls.put.push(this);
      if (overrides.put) overrides.put(this, calls.put.length);
      else queueMicrotask(() => this.finish(200));
    }
    finish(status) {
      if (!this.active) return;
      this.active = false;
      active -= 1;
      this.status = status;
      this.upload.onprogress?.({ loaded: this.body.size });
      this.onload?.();
    }
    abort() {
      aborts += 1;
      if (this.active) { active -= 1; this.active = false; }
      this.onabort?.();
    }
  }
  const exports = {};
  const context = {
    exports, Error, TypeError, DOMException, AbortController, XMLHttpRequest: FakeXHR,
    process: { env: {} },
    fetch: overrides.transport,
    require(name) {
      assert.equal(name, "@/lib/teamApi");
      return api;
    },
    setTimeout(callback, delay) {
      if (delay === 30000 && overrides.controlTimers) {
        const id = {};
        overrides.controlTimers.set(id, callback);
        return id;
      }
      if (delay < 120000) return setTimeout(callback, 0);
      return setTimeout(callback, delay).unref();
    },
    clearTimeout(id) {
      if (overrides.controlTimers?.delete(id)) return;
      clearTimeout(id);
    },
  };
  if (overrides.transport) {
    const apiExports = {};
    const apiSource = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../lib/teamApi.ts"), "utf8"), {
      compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
    }).outputText;
    vm.runInNewContext(apiSource, { ...context, exports: apiExports });
    api = apiExports;
  }
  vm.runInNewContext(output, context, { filename });
  const file = { name: "synthetic.mp4", type: "video/mp4", size: 8,
    slice(start, end) { return { size: Math.max(0, Math.min(this.size, end) - start) }; } };
  const options = { token: "synthetic-token", teamId: 3, file, title: "Synthetic game",
    clientRequestId: "00000000-0000-4000-8000-000000000001" };
  return { ...exports, api, calls, upload, options,
    get active() { return active; }, get maximumActive() { return maximumActive; },
    get aborts() { return aborts; } };
}

test("new upload sends correct parts and completes once", async () => {
  const current = harness();
  const progress = [];
  const result = await current.uploadFilm({ ...current.options, onProgress: (...value) => progress.push(value) });
  assert.equal(result.status, "processing");
  assert.equal(current.calls.start[0][2].client_request_id, current.options.clientRequestId);
  assert.equal(current.calls.put.length, 2);
  assert.equal(current.calls.complete.length, 1);
  assert.deepEqual(progress.at(-1), [8, 8]);
});

test("pre-aborted upload does not create a remote session", async () => {
  const current = harness();
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(current.uploadFilm({ ...current.options, signal: controller.signal }), /Upload paused/);
  assert.equal(current.calls.start.length, 0);
});

test("abort during setup preserves the recovered session without transferring", async () => {
  const controller = new AbortController();
  const current = harness({ start: () => {
    controller.abort();
    return { upload: { id: 7, status: "uploading", size_bytes: 8 }, part_size: 4, part_count: 2 };
  } });
  await assert.rejects(current.uploadFilm({ ...current.options, signal: controller.signal }), (error) => {
    assert.equal(error.session.uploadId, 7);
    return /Upload paused/.test(error.message);
  });
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 0);
});

test("valid resume skips confirmed parts without creating a session", async () => {
  const current = harness({ list: () => [{ part_number: 1, size: 4 }] });
  await current.uploadFilm({ ...current.options, resume: { uploadId: 7, partSize: 4, partCount: 2 } });
  assert.equal(current.calls.start.length, 0);
  assert.equal(current.calls.put.length, 1);
  assert.match(current.calls.put[0].url, /\/2$/);
});

test("incorrect saved part sizes are reuploaded", async () => {
  const current = harness({ list: () => [{ part_number: 1, size: 3 }, { part_number: 2, size: 4 }] });
  await current.uploadFilm(current.options);
  assert.equal(current.calls.put.length, 1);
  assert.match(current.calls.put[0].url, /\/1$/);
});

test("out-of-range saved parts cannot satisfy completion", async () => {
  const current = harness({ list: () => [{ part_number: 0, size: 4 }, { part_number: 3, size: 4 }] });
  await current.uploadFilm(current.options);
  assert.equal(current.calls.put.length, 2);
});

test("mismatched session geometry fails before transfer or completion", async () => {
  const current = harness();
  await assert.rejects(current.uploadFilm({ ...current.options,
    resume: { uploadId: 7, partSize: 4, partCount: 3 } }), /does not match/);
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 0);
});

test("server file-size mismatch cannot resume", async () => {
  const current = harness({ fetch: () => ({ id: 7, status: "uploading", size_bytes: 9 }) });
  await assert.rejects(current.uploadFilm({ ...current.options,
    resume: { uploadId: 7, partSize: 4, partCount: 2 } }), /does not match/);
  assert.equal(current.calls.list.length, 0);
});

test("already received upload returns current state without PUT or completion", async () => {
  const current = harness({ start: () => ({
    upload: { id: 7, status: "ready", size_bytes: 8 }, part_size: 4, part_count: 2,
  }) });
  assert.equal((await current.uploadFilm(current.options)).status, "ready");
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 0);
});

test("lost completion response preserves session and resume reconciles without POST replay", async () => {
  let attempts = 0;
  const current = harness({ complete: () => {
    if (++attempts === 1) throw new TypeError("Synthetic response loss");
    return { id: 7, status: "processing" };
  } });
  await assert.rejects(current.uploadFilm(current.options), (error) => {
    assert.equal(error.session.uploadId, 7);
    return true;
  });
  current.upload.status = "processing";
  await current.uploadFilm({ ...current.options, resume: { uploadId: 7, partSize: 4, partCount: 2 } });
  assert.equal(current.calls.complete.length, 1);
  assert.equal(current.calls.start.length, 1);
  assert.equal(current.calls.put.length, 2);
});

test("completion validation failure is not retried", async () => {
  const current = harness({ complete: () => { throw new TeamApiError("Invalid completion", 400); } });
  await assert.rejects(current.uploadFilm(current.options), /Invalid completion/);
  assert.equal(current.calls.complete.length, 1);
});

test("part PUT retries do not replay signing POST", async () => {
  const current = harness({ put: (xhr, attempt) => queueMicrotask(() => xhr.finish(attempt === 1 ? 503 : 200)) });
  await current.uploadFilm(current.options);
  assert.equal(current.calls.put.length, 3);
  assert.equal(current.calls.sign.length, 2);
});

test("storage 403 refreshes only the rejected part URL before retry", async () => {
  let generation = 0;
  const current = harness({
    list: () => [{ part_number: 2, size: 4 }],
    sign: () => [{ part_number: 1, url: `https://synthetic.invalid/generation/${++generation}` }],
    put: (xhr) => queueMicrotask(() => xhr.finish(xhr.url.endsWith("/1") ? 403 : 200)),
  });
  const result = await current.uploadFilm(current.options);
  assert.equal(result.status, "processing");
  assert.equal(current.calls.sign.length, 2);
  assert.equal(current.calls.put.length, 2);
  assert.notEqual(current.calls.put[0].url, current.calls.put[1].url);
  assert.deepEqual(current.calls.sign.map((call) => Array.from(call[3])), [[1], [1]]);
  assert.equal(current.calls.complete.length, 1);
});

test("storage 403 recovery retains the four-attempt bound", async () => {
  const current = harness({
    list: () => [{ part_number: 2, size: 4 }],
    put: (xhr) => queueMicrotask(() => xhr.finish(403)),
  });
  await assert.rejects(current.uploadFilm(current.options), (error) => {
    assert.equal(error.session.uploadId, 7);
    return /Part upload failed \(403\)/.test(error.message);
  });
  assert.equal(current.calls.put.length, 4);
  assert.equal(current.calls.sign.length, 4);
  assert.equal(current.calls.complete.length, 0);
});

test("failed signature renewal is not automatically replayed", async () => {
  let generation = 0;
  const current = harness({
    list: () => [{ part_number: 2, size: 4 }],
    sign: () => {
      if (++generation > 1) throw new TeamApiError("Renewal rejected", 403);
      return [{ part_number: 1, url: "https://synthetic.invalid/rejected" }];
    },
    put: (xhr) => queueMicrotask(() => xhr.finish(403)),
  });
  await assert.rejects(current.uploadFilm(current.options), (error) => {
    assert.equal(error.session.uploadId, 7);
    return error.message === "Renewal rejected";
  });
  assert.equal(current.calls.sign.length, 2);
  assert.equal(current.calls.put.length, 1);
  assert.equal(current.calls.complete.length, 0);
});

test("abort after rejected PUT cannot request another signature", async () => {
  const controller = new AbortController();
  const current = harness({
    list: () => [{ part_number: 2, size: 4 }],
    put: (xhr) => queueMicrotask(() => { xhr.finish(403); controller.abort(); }),
  });
  await assert.rejects(current.uploadFilm({ ...current.options, signal: controller.signal }), /Upload paused/);
  assert.equal(current.calls.sign.length, 1);
  assert.equal(current.calls.put.length, 1);
  assert.equal(current.calls.complete.length, 0);
});

test("abort during signature renewal cannot issue a late PUT", async () => {
  const controller = new AbortController();
  let generation = 0;
  const current = harness({
    list: () => [{ part_number: 2, size: 4 }],
    sign: () => {
      if (++generation > 1) controller.abort();
      return [{ part_number: 1, url: `https://synthetic.invalid/generation/${generation}` }];
    },
    put: (xhr) => queueMicrotask(() => xhr.finish(403)),
  });
  await assert.rejects(current.uploadFilm({ ...current.options, signal: controller.signal }), /Upload paused/);
  assert.equal(current.calls.sign.length, 2);
  assert.equal(current.calls.put.length, 1);
  assert.equal(current.calls.complete.length, 0);
});

test("abort after signing does not issue a late PUT", async () => {
  const controller = new AbortController();
  const current = harness({ sign: () => {
    controller.abort();
    return [{ part_number: 1, url: "https://synthetic.invalid/part/1" }];
  } });
  await assert.rejects(current.uploadFilm({ ...current.options, signal: controller.signal }), /Upload paused/);
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 0);
});

test("permanent completion response loss is not replayed", async () => {
  const current = harness({ complete: () => { throw new TypeError("Synthetic response loss"); } });
  await assert.rejects(current.uploadFilm(current.options), /Synthetic response loss/);
  assert.equal(current.calls.complete.length, 1);
  assert.equal(current.calls.put.length, 2);
});

test("received-byte conflict reconciles completion without PUTs", async () => {
  const current = harness({ list: () => {
    throw new TeamApiError("Film bytes already received; complete the upload to reconcile its state.", 409);
  } });
  const result = await current.uploadFilm(current.options);
  assert.equal(result.status, "processing");
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 1);
});

test("unrelated part conflict cannot trigger completion", async () => {
  const current = harness({ list: () => { throw new TeamApiError("Film size mismatch", 409); } });
  await assert.rejects(current.uploadFilm(current.options), /Film size mismatch/);
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 0);
});

test("failed worker waits for sibling signing before returning", async () => {
  let releaseSibling;
  const sibling = new Promise((resolve) => { releaseSibling = resolve; });
  let failedAttempts = 0;
  const current = harness({ sign: (token, team, id, parts) => {
    if (parts[0] === 2) return sibling;
    failedAttempts += 1;
    throw new Error("Original signing failure");
  } });
  let settled = false;
  const pending = current.uploadFilm(current.options).then(
    () => { settled = true; throw new Error("Unexpected upload success"); },
    (error) => { settled = true; return error; },
  );
  for (let attempt = 0; attempt < 50 && failedAttempts < 1; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 1));
  }
  assert.equal(failedAttempts, 1);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(settled, false);
  releaseSibling([{ part_number: 2, url: "https://synthetic.invalid/part/2" }]);
  const error = await pending;
  assert.equal(error.message, "Original signing failure");
  assert.equal(current.calls.put.length, 0);
  assert.equal(current.calls.complete.length, 0);
});

test("pause aborts in-flight parts and prevents completion", async () => {
  const controller = new AbortController();
  const current = harness({ put: () => queueMicrotask(() => controller.abort()) });
  await assert.rejects(current.uploadFilm({ ...current.options, signal: controller.signal }), /Upload paused/);
  assert.equal(current.active, 0);
  assert.ok(current.aborts > 0);
  assert.equal(current.calls.complete.length, 0);
});

test("worker concurrency remains bounded to four parts", async () => {
  const current = harness({ start: () => ({ upload: { id: 7, status: "uploading", size_bytes: 24 },
    part_size: 4, part_count: 6 }) });
  current.options.file.size = 24;
  await current.uploadFilm(current.options);
  assert.equal(current.calls.put.length, 6);
  assert.equal(current.maximumActive, 4);
});

test("cancellation of an already received upload preserves it", async () => {
  const current = harness({ fetch: () => ({ id: 7, status: "processing" }) });
  const result = await current.cancelFilmUpload({ ...current.options,
    resume: { uploadId: 7, partSize: 4, partCount: 2 } });
  assert.equal(result.status, "received");
  assert.equal(current.calls.abort.length, 0);
});

test("confirmed missing upload is a successful cancellation", async () => {
  const current = harness({ fetch: () => { throw new TeamApiError("Upload not found", 404); } });
  const result = await current.cancelFilmUpload({ ...current.options,
    resume: { uploadId: 7, partSize: 4, partCount: 2 } });
  assert.equal(result.status, "cancelled");
  assert.equal(current.calls.start.length, 0);
});

test("ambiguous cancellation retains the session for recovery", async () => {
  const current = harness({ abort: () => { throw new TeamApiError("Storage unavailable", 502); } });
  await assert.rejects(current.cancelFilmUpload({ ...current.options,
    resume: { uploadId: 7, partSize: 4, partCount: 2 } }), (error) => {
    assert.equal(error.session.uploadId, 7);
    assert.equal(error.cancelled, false);
    return true;
  });
});

const flushControls = async () => { for (let step = 0; step < 30; step += 1) await Promise.resolve(); };
const never = () => new Promise(() => {});

test("upload HTTP failures retain typed status for arbitrary JSON error bodies", async () => {
  for (const body of [null, 17, "upstream error", [], {}, { detail: [null, 17, {}, { msg: "Invalid file" }] }, { message: { unexpected: true } }]) {
    const current = harness({ transport: async () => ({ ok: false, status: 502, json: async () => body }) });
    for (const invoke of [
      () => current.api.startFilmUpload("token", 3, {}),
      () => current.api.abortFilmUpload("token", 3, 7),
    ]) {
      await assert.rejects(invoke(), (error) => {
        assert.equal(error.name, "TeamApiError");
        assert.equal(error.status, 502);
        assert.equal(typeof error.message, "string");
        assert.ok(error.message.length);
        return true;
      });
    }
  }
});

test("actual upload APIs bound pending headers and success/error bodies without replay", async () => {
  for (const phase of ["headers", "body", "error-body"]) {
    for (const endpoint of ["start", "list", "sign", "complete", "fetch", "abort"]) {
      const timers = new Map();
      const requests = [];
      const current = harness({ controlTimers: timers, transport: (...args) => {
        requests.push(args);
        return phase === "headers" ? never() : Promise.resolve({ ok: phase !== "error-body", status: 502, json: never });
      } });
      const invoke = (signal) => ({
        start: () => current.api.startFilmUpload("token", 3, {}, signal),
        list: () => current.api.listFilmUploadParts("token", 3, 7, signal),
        sign: () => current.api.signFilmUploadParts("token", 3, 7, [1], signal),
        complete: () => current.api.completeFilmUpload("token", 3, 7, signal),
        fetch: () => current.api.fetchGameUpload("token", 3, 7, signal),
        abort: () => current.api.abortFilmUpload("token", 3, 7, signal),
      })[endpoint]();
      if (endpoint === "abort" && phase === "body") continue;
      const pending = invoke();
      const rejected = assert.rejects(pending, /took too long/);
      await flushControls();
      for (const callback of [...timers.values()]) callback();
      await rejected;
      assert.equal(requests.length, 1);
      assert.equal(requests[0][1].signal.aborted, true);
      assert.equal(timers.size, 0);
      const controller = new AbortController();
      const paused = assert.rejects(invoke(controller.signal), { name: "AbortError" });
      controller.abort();
      await paused;
      assert.equal(timers.size, 0);
      const before = requests.length;
      await assert.rejects(invoke(controller.signal), { name: "AbortError" });
      assert.equal(requests.length, before);
    }
  }
});

test("actual-source pause cancels every pending control phase and resume reconciles ambiguity", async () => {
  for (const phase of ["headers", "body"]) {
    for (const stalled of ["uploads", "upload/parts", "upload/sign", "upload/complete", "7"]) {
      const timers = new Map();
      const requests = [];
      let paused = false;
      const record = { id: 7, status: "uploading", size_bytes: 8 };
      const session = { uploadId: 7, partSize: 4, partCount: 2 };
      const current = harness({ controlTimers: timers, transport: async (url, init) => {
        requests.push({ url, init });
        if (!paused && url.endsWith(`/${stalled}`)) {
          return phase === "headers" ? never() : { ok: true, json: never };
        }
        let data = record;
        if (url.endsWith("/uploads")) data = { upload: record, part_size: 4, part_count: 2 };
        if (url.endsWith("/parts")) data = [];
        if (url.endsWith("/sign")) data = [{ part_number: 1, url: "https://synthetic.invalid/part" }];
        return { ok: true, json: async () => data };
      } });
      const controller = new AbortController();
      let savedSession = stalled === "7" ? session : null;
      const pending = current.uploadFilm({ ...current.options, resume: savedSession, signal: controller.signal,
        onSession: (value) => { savedSession = value; } });
      const rejected = assert.rejects(pending, (error) => {
        assert.match(error.message, /Upload paused/);
        assert.equal(error.session?.uploadId ?? null, savedSession?.uploadId ?? null);
        return true;
      });
      for (let step = 0; step < 10 && !requests.some(({ url }) => url.endsWith(`/${stalled}`)); step += 1) {
        await new Promise((resolve) => setImmediate(resolve));
      }
      assert.ok(requests.some(({ url }) => url.endsWith(`/${stalled}`)), `${phase}: ${stalled}`);
      paused = true;
      controller.abort();
      await rejected;
      assert.equal(timers.size, 0);
      record.status = "processing";
      const before = requests.length;
      const result = await current.uploadFilm({ ...current.options, resume: savedSession });
      assert.equal(result.status, "processing");
      const resumed = requests.slice(before);
      assert.equal(resumed.length, 1);
      if (!savedSession) {
        assert.equal(JSON.parse(resumed[0].init.body).client_request_id, current.options.clientRequestId);
      } else {
        assert.notEqual(resumed[0].init.method, "POST");
      }
    }
  }
});

test("actual-source creation timeout keeps the original request identity for explicit resume", async () => {
  const timers = new Map();
  const requests = [];
  let recovered = false;
  const current = harness({ controlTimers: timers, transport: async (url, init) => {
    requests.push({ url, init });
    if (!recovered) return { ok: true, json: never };
    return { ok: true, json: async () => ({ upload: { id: 7, status: "processing", size_bytes: 8 }, part_size: 4, part_count: 2 }) };
  } });
  const rejected = assert.rejects(current.uploadFilm(current.options), (error) => {
    assert.match(error.message, /took too long/);
    assert.equal(error.session, null);
    assert.equal(error.cancelled, false);
    return true;
  });
  await flushControls();
  for (const callback of [...timers.values()]) callback();
  await rejected;
  assert.equal(requests.length, 1);
  recovered = true;
  assert.equal((await current.uploadFilm(current.options)).id, 7);
  assert.equal(requests.length, 2);
  assert.equal(JSON.parse(requests[0].init.body).client_request_id, JSON.parse(requests[1].init.body).client_request_id);
});

test("actual control wrapper preserves tombstones, missing uploads, and empty DELETE success", async () => {
  let response;
  const current = harness({ controlTimers: new Map(), transport: async () => response });
  response = { ok: false, status: 409, json: async () => ({ detail: "This film upload request was cancelled or deleted. Start a new upload to send this film again." }) };
  await assert.rejects(current.uploadFilm(current.options), (error) => error.cancelled === true);
  response = { ok: false, status: 404, json: async () => ({ detail: "Upload not found" }) };
  assert.equal((await current.cancelFilmUpload({ ...current.options, resume: { uploadId: 7, partSize: 4, partCount: 2 } })).status, "cancelled");
  await current.api.abortFilmUpload("token", 3, 7);
  response = { ok: true, status: 204, json: () => { throw new Error("Must not read an empty DELETE body"); } };
  await current.api.abortFilmUpload("token", 3, 7);
});
