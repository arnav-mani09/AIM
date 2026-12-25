const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/film/[uploadId]/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const output = ts.transpileModule(source + "\nexport { FilmEditor };", {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const element = (type, props) => ({ type, props: props || {} });
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node)
  ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);
function nodes(node, predicate) {
  if (!node || typeof node !== "object") return [];
  if (Array.isArray(node)) return node.flatMap((child) => nodes(child, predicate));
  return [...(predicate(node) ? [node] : []), ...nodes(node.props.children, predicate)];
}
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
async function mount() {
  const slots = [], effects = [], intervals = new Map();
  let cursor = 0, intervalId = 0;
  const reads = { upload: [], segments: [], playback: [], publish: [], create: [], retry: [] };
  const request = (kind) => (...args) => {
    const pending = { ...deferred(), args };
    reads[kind].push(pending);
    return pending.promise;
  };
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!(index in slots)) slots[index] = typeof initial === "function" ? initial() : initial;
      return [slots[index], (value) => { slots[index] = typeof value === "function" ? value(slots[index]) : value; }];
    },
    useRef(initial) { return react.useState(() => ({ current: initial }))[0]; },
    useMemo(factory) { cursor++; return factory(); },
    useCallback(callback) { cursor++; return callback; },
    useEffect(effect, deps) {
      const index = cursor++, previous = slots[index];
      if (!previous || !deps || deps.some((value, offset) => !Object.is(value, previous.deps[offset]))) {
        previous?.cleanup?.();
        slots[index] = { deps };
        effects.push(() => { slots[index].cleanup = effect(); });
      }
    },
    useLayoutEffect(effect, deps) { react.useEffect(effect, deps); },
  };
  const subject = { exports: {} };
  vm.runInNewContext(output, {
    module: subject, exports: subject.exports, Error,
    window: { crypto: require("node:crypto"), localStorage: { getItem: () => "synthetic-token" }, addEventListener() {}, removeEventListener() {} },
    setInterval(callback) { intervals.set(++intervalId, callback); return intervalId; },
    clearInterval(id) { intervals.delete(id); },
    require(specifier) {
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element, Fragment: "fragment" };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "next/navigation") return { useRouter: () => router };
      if (specifier === "@/lib/teamApi") return {
        fetchGameUpload: request("upload"), fetchFilmSegments: request("segments"),
        fetchFilmPlaybackUrl: request("playback"), publishFilmSegment: request("publish"),
        createFilmSegment: request("create"),
        retryFilmProcessing: request("retry"),
      };
      if (specifier === "@/lib/dateTime") return { formatLocalDateTime: () => "Synthetic date" };
      if (specifier === "@/lib/filmIntake") return { filmStatusLabel: (status) => status };
      throw new Error(`Unexpected import ${specifier}`);
    },
  });
  const router = { push() { throw new Error("Unexpected redirect"); } };
  function render() {
    cursor = 0;
    const tree = subject.exports.FilmEditor({ teamId: "1", uploadId: 11 });
    for (const effect of effects.splice(0)) effect();
    return tree;
  }
  async function flush() {
    for (let turn = 0; turn < 12; turn++) { render(); await Promise.resolve(); }
    return render();
  }
  await flush();
  return {
    reads, render, flush, intervals,
    async ready({ metadata = true } = {}) {
      reads.upload.at(-1).resolve({ id: 11, title: "Authorized game", status: "ready", uploaded_at: "2026-12-15" });
      await flush();
      reads.playback.at(-1).resolve({ url: "synthetic-film" });
      await flush();
      if (metadata) {
        const video = nodes(render(), (node) => node.type === "video")[0];
        video.props.ref.current = { duration: 3600, currentTime: 0 };
        video.props.onLoadedMetadata();
        await flush();
      }
    },
    click(label) {
      const button = nodes(render(), (node) => node.type === "button" && text(node) === label)[0];
      assert.ok(button, `Missing ${label}`);
      return button.props.onClick();
    },
    submit() { return nodes(render(), (node) => node.type === "form")[0].props.onSubmit({ preventDefault() {} }); },
    close() { for (const slot of slots) slot?.cleanup?.(); },
  };
}

(async () => {
  const transport = { exports: {} }, requests = [];
  const apiSource = fs.readFileSync(path.resolve(__dirname, "../lib/teamApi.ts"), "utf8");
  vm.runInNewContext(ts.transpileModule(apiSource, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  }).outputText, {
    module: transport, exports: transport.exports, Error, AbortController, DOMException,
    setTimeout, clearTimeout,
    process: { env: { NEXT_PUBLIC_BASE_URL: "https://synthetic.invalid" } },
    fetch: async (url, init) => {
      requests.push({ url, init });
      return { ok: true, json: async () => ({ id: 11, status: "processing" }) };
    },
  });
  await transport.exports.retryFilmProcessing("synthetic-token", 1, 11);
  assert.equal(requests[0].url, "https://synthetic.invalid/api/v1/teams/1/film/11/processing/retry");
  assert.equal(requests[0].init.method, "POST");
  assert.equal(requests[0].init.headers.Authorization, "Bearer synthetic-token");
  assert.equal(requests[0].init.body, undefined, "Processing retry must not replace source or event data");

  const failedFilm = { id: 11, title: "Saved source", status: "error", processing_error: "Worker failed" };
  const processingRetry = await mount();
  processingRetry.reads.upload[0].resolve(failedFilm);
  await processingRetry.flush();
  const retryButton = nodes(processingRetry.render(), (node) => node.type === "button" && text(node) === "Retry processing")[0];
  assert.ok(retryButton, "A failed stored film must offer processing recovery without re-upload");
  const restarting = retryButton.props.onClick();
  await retryButton.props.onClick();
  assert.equal(processingRetry.reads.retry.length, 1, "Same-turn retry clicks must send only one POST");
  assert.deepEqual(Array.from(processingRetry.reads.retry[0].args), ["synthetic-token", 1, 11]);
  await processingRetry.flush();
  assert.ok(text(processingRetry.render()).includes("Requesting processing…"));
  processingRetry.reads.retry[0].resolve({ ...failedFilm, status: "processing", processing_error: null });
  await restarting;
  await processingRetry.flush();
  assert.equal(processingRetry.reads.upload.length, 2, "Retry must reconcile with persisted status");
  assert.ok(!text(processingRetry.render()).includes("Worker failed"));
  processingRetry.reads.upload[1].resolve({ ...failedFilm, status: "processing", processing_error: null });
  await processingRetry.flush();
  assert.equal(processingRetry.intervals.size, 1, "Recovered processing must resume polling");
  [...processingRetry.intervals.values()][0]();
  await processingRetry.flush();
  processingRetry.reads.upload[2].resolve({ ...failedFilm, status: "ready", processing_error: null });
  await processingRetry.flush();
  assert.ok(text(processingRetry.render()).includes("Review shots"));
  assert.equal(processingRetry.intervals.size, 0);
  assert.equal(processingRetry.reads.create.length, 0);
  assert.equal(processingRetry.reads.publish.length, 0);
  processingRetry.close();

  const ambiguousRetry = await mount();
  ambiguousRetry.reads.upload[0].resolve(failedFilm);
  await ambiguousRetry.flush();
  const uncertain = ambiguousRetry.click("Retry processing");
  ambiguousRetry.reads.retry[0].reject(new Error("Response lost"));
  await uncertain;
  await ambiguousRetry.flush();
  assert.equal(ambiguousRetry.reads.retry.length, 1, "Ambiguous response must not auto-repeat the POST");
  assert.ok(text(ambiguousRetry.render()).includes("Response lost"));
  ambiguousRetry.reads.upload[1].resolve({ ...failedFilm, status: "ready", processing_error: null });
  await ambiguousRetry.flush();
  assert.ok(!text(ambiguousRetry.render()).includes("Response lost"));
  assert.ok(text(ambiguousRetry.render()).includes("Review shots"));
  ambiguousRetry.close();

  for (const outcome of ["resolve", "reject"]) {
    const departedRetry = await mount();
    departedRetry.reads.upload[0].resolve(failedFilm);
    await departedRetry.flush();
    const pending = departedRetry.click("Retry processing");
    await departedRetry.flush();
    const before = text(departedRetry.render());
    departedRetry.close();
    departedRetry.reads.retry[0][outcome](outcome === "resolve"
      ? { ...failedFilm, status: "processing" } : new Error("Abandoned retry"));
    await pending;
    assert.equal(text(departedRetry.render()), before, "Abandoned retry must not change the old workspace");
    assert.equal(departedRetry.reads.upload.length, 1);
  }

  const workspace = await mount();
  await workspace.ready();
  assert.equal(nodes(workspace.render(), (node) => node.type === "video").length, 1,
    "Pending segments must not hold playback behind page loading");
  workspace.reads.segments[0].reject(new Error("Segments unavailable"));
  await workspace.flush();
  assert.equal(nodes(workspace.render(), (node) => node.type === "video").length, 1);
  assert.ok(text(workspace.render()).includes("Segments unavailable"));
  assert.equal(workspace.intervals.size, 0, "Ready metadata must stop processing polling");
  workspace.click("Retry segments");
  await workspace.flush();
  assert.equal(workspace.reads.segments.length, 2);
  workspace.reads.segments[1].resolve([{ id: 7, label: "Late run", start_second: 10, end_second: 20 }]);
  await workspace.flush();
  assert.ok(text(workspace.render()).includes("Late run"));
  assert.ok(!text(workspace.render()).includes("Segments unavailable"));
  const publication = workspace.click("Publish clip");
  workspace.reads.publish[0].reject(new Error("Publishing unavailable"));
  await publication;
  await workspace.flush();
  assert.equal(nodes(workspace.render(), (node) => node.type === "video").length, 1);
  assert.ok(text(workspace.render()).includes("Publishing unavailable"));
  const retry = workspace.click("Publish clip");
  workspace.reads.publish[1].resolve({ id: 5, title: "Published moment" });
  await retry;
  await workspace.flush();
  assert.ok(text(workspace.render()).includes("Published moment"));
  assert.ok(!text(workspace.render()).includes("Publishing unavailable"));
  workspace.close();

  for (const buttonIndex of [0, 1]) {
    const early = await mount();
    await early.ready({ metadata: false });
    const video = nodes(early.render(), (node) => node.type === "video")[0];
    video.props.ref.current = { duration: NaN, currentTime: 0 };
    const currentButton = nodes(early.render(), (node) => node.type === "button" && text(node) === "Use current time")[buttonIndex];
    currentButton.props.onClick();
    await early.flush();
    const control = (id) => nodes(early.render(), (node) => node.props.id === id)[0];
    assert.equal(control("segment-start").props.value, 0);
    assert.equal(control("segment-end").props.value, 0);
    assert.equal(currentButton.props.disabled, true);
    assert.equal(nodes(early.render(), (node) => node.type === "button" && text(node) === "Save segment")[0].props.disabled, true);
    const prematureSave = early.submit();
    early.reads.create[0]?.resolve({ id: 90, start_second: 0, end_second: 0 });
    await prematureSave;
    assert.equal(early.reads.create.length, 0, "Invalid initial bounds must not reach the API");
    video.props.ref.current = { duration: 3600, currentTime: 0 };
    video.props.onLoadedMetadata();
    await early.flush();
    assert.equal(control("segment-start").props.value, 0);
    assert.equal(control("segment-end").props.value, 3600);
    const validSave = early.submit();
    assert.deepEqual([early.reads.create[0].args[3].start_second, early.reads.create[0].args[3].end_second], [0, 3600]);
    early.reads.create[0].resolve({ id: 91, start_second: 0, end_second: 3600 });
    await validSave;
    early.close();
  }

  for (const outcome of ["success", "failure"]) {
    const draft = await mount();
    await draft.ready();
    const label = () => nodes(draft.render(), (node) => node.type === "input" && node.props.type === "text")[0];
    const notes = () => nodes(draft.render(), (node) => node.type === "textarea")[0];
    label().props.onChange({ target: { value: "First clip" } });
    notes().props.onChange({ target: { value: "First notes" } });
    await draft.flush();
    const saving = draft.submit();
    await draft.submit();
    assert.equal(draft.reads.create.length, 1, "A pending save must block duplicate submission");
    label().props.onChange({ target: { value: "Next clip" } });
    notes().props.onChange({ target: { value: "Next notes" } });
    nodes(draft.render(), (node) => node.props.id === "segment-start")[0].props.onChange({ target: { value: "30" } });
    await draft.flush();
    nodes(draft.render(), (node) => node.props.id === "segment-end")[0].props.onChange({ target: { value: "40" } });
    await draft.flush();
    if (outcome === "success") draft.reads.create[0].resolve({ id: 92, label: "First clip", notes: "First notes", start_second: 0, end_second: 3600 });
    else draft.reads.create[0].reject(new Error("First save failed"));
    await saving;
    await draft.flush();
    assert.equal(label().props.value, "Next clip");
    assert.equal(notes().props.value, "Next notes");
    assert.deepEqual([draft.reads.create[0].args[3].label, draft.reads.create[0].args[3].notes], ["First clip", "First notes"]);
    assert.deepEqual([nodes(draft.render(), (node) => node.props.id === "segment-start")[0].props.value,
      nodes(draft.render(), (node) => node.props.id === "segment-end")[0].props.value], [30, 40]);
    const nextSave = draft.submit();
    const nextPayload = draft.reads.create[1].args[3];
    assert.deepEqual([nextPayload.label, nextPayload.notes, nextPayload.start_second, nextPayload.end_second], ["Next clip", "Next notes", 30, 40]);
    draft.reads.create[1].resolve({ id: 93, ...nextPayload });
    await nextSave;
    draft.close();
  }

  const concurrent = await mount();
  await concurrent.ready();
  const save = concurrent.submit();
  concurrent.reads.create[0].resolve({ id: 8, label: "New manual cut", start_second: 30, end_second: 40 });
  await save;
  await concurrent.flush();
  concurrent.reads.segments[0].resolve([{ id: 7, label: "Existing cut", start_second: 10, end_second: 20 }]);
  await concurrent.flush();
  assert.ok(text(concurrent.render()).includes("New manual cut"), "A late list must not discard a saved segment");
  assert.ok(text(concurrent.render()).includes("Existing cut"));
  assert.equal(nodes(concurrent.render(), (node) => node.type === "video").length, 1);
  concurrent.close();

  const readBeforeSave = await mount();
  await readBeforeSave.ready();
  const overlappingSave = readBeforeSave.submit();
  const savedSegment = { id: 8, label: "Single saved cut", start_second: 30, end_second: 40 };
  readBeforeSave.reads.segments[0].resolve([savedSegment]);
  await readBeforeSave.flush();
  readBeforeSave.reads.create[0].resolve({ ...savedSegment, label: "Canonical saved cut" });
  await overlappingSave;
  await readBeforeSave.flush();
  assert.equal(nodes(readBeforeSave.render(), (node) => node.type === "li").length, 1,
    "An overlapping list and save for the same segment must render one card");
  assert.ok(text(readBeforeSave.render()).includes("Canonical saved cut"));
  readBeforeSave.close();

  const recoveredRange = await mount();
  await recoveredRange.ready();
  const rangeVideo = () => nodes(recoveredRange.render(), (node) => node.type === "video")[0];
  const rangeControl = (id) => nodes(recoveredRange.render(), (node) => node.props.id === id)[0];
  async function loadRangeMetadata(duration) {
    rangeVideo().props.ref.current = { duration };
    rangeVideo().props.onLoadedMetadata();
    await recoveredRange.flush();
  }
  await loadRangeMetadata(3600);
  assert.equal(rangeControl("segment-start").props.value, 0);
  assert.equal(rangeControl("segment-end").props.value, 3600);
  rangeControl("segment-start").props.onChange({ target: { value: "30" } });
  await recoveredRange.flush();
  rangeControl("segment-end").props.onChange({ target: { value: "40" } });
  await recoveredRange.flush();
  rangeVideo().props.onError();
  await recoveredRange.flush();
  recoveredRange.click("Retry video");
  await recoveredRange.flush();
  recoveredRange.reads.playback[1].resolve({ url: "recovered-film" });
  await recoveredRange.flush();
  await loadRangeMetadata(3600);
  assert.equal(rangeControl("segment-start").props.value, 30);
  assert.equal(rangeControl("segment-end").props.value, 40);
  for (const currentTime of [NaN, Infinity]) {
    rangeVideo().props.ref.current = { duration: 3600, currentTime };
    nodes(recoveredRange.render(), (node) => node.type === "button" && text(node) === "Use current time")[0].props.onClick();
    await recoveredRange.flush();
    assert.equal(rangeControl("segment-start").props.value, 30);
    assert.equal(rangeControl("segment-end").props.value, 40);
  }
  for (const invalidDuration of [NaN, Infinity, -1, 0]) await loadRangeMetadata(invalidDuration);
  assert.equal(rangeControl("segment-start").props.value, 30);
  assert.equal(rangeControl("segment-end").props.value, 40);
  const rangeSave = recoveredRange.submit();
  assert.equal(recoveredRange.reads.create[0].args[3].start_second, 30);
  assert.equal(recoveredRange.reads.create[0].args[3].end_second, 40);
  recoveredRange.reads.create[0].resolve(savedSegment);
  await rangeSave;
  recoveredRange.close();

  const failed = await mount();
  failed.reads.upload[0].reject(new Error("Film unavailable"));
  await failed.flush();
  assert.ok(text(failed.render()).includes("Film unavailable"));
  assert.equal(failed.reads.segments.length, 0);
  assert.equal(failed.reads.playback.length, 0);
  assert.equal(failed.intervals.size, 0, "Initial failure must not repeatedly retry authorization errors");
  failed.click("Retry film status");
  await failed.flush();
  assert.equal(failed.reads.upload.length, 2);
  assert.deepEqual(Array.from(failed.reads.upload[1].args), ["synthetic-token", 1, 11]);
  failed.reads.upload[1].resolve({ id: 11, title: "Recovered film", status: "processing" });
  await failed.flush();
  assert.ok(!text(failed.render()).includes("Film unavailable"));
  assert.equal(failed.intervals.size, 1, "Recovered processing film must resume polling");
  failed.reads.playback[0].resolve({ url: "synthetic-recovered-film" });
  await failed.flush();
  [...failed.intervals.values()][0]();
  await failed.flush();
  failed.reads.upload[2].reject(new Error("Status connection lost"));
  await failed.flush();
  assert.ok(text(failed.render()).includes("Status connection lost"));
  assert.ok(text(failed.render()).includes("Showing the last loaded film status"));
  assert.equal(nodes(failed.render(), (node) => node.type === "video").length, 1);
  assert.equal(failed.intervals.size, 1, "Transient poll failure must not stop polling");
  failed.click("Retry film status");
  await failed.flush();
  assert.equal(failed.intervals.size, 0, "Manual retry must clean up the previous poller");
  assert.equal(nodes(failed.render(), (node) => node.type === "video").length, 1);
  failed.reads.upload[3].resolve({ id: 11, title: "Recovered film", status: "ready" });
  await failed.flush();
  assert.ok(!text(failed.render()).includes("Status connection lost"));
  assert.ok(text(failed.render()).includes("Review shots"));
  assert.equal(failed.intervals.size, 0);
  assert.equal(failed.reads.playback.length, 1, "Status recovery must preserve the existing player");
  failed.close();

  const abandoned = await mount();
  await abandoned.ready();
  abandoned.close();
  abandoned.reads.segments[0].resolve([{ id: 9, label: "Stale result", start_second: 0, end_second: 1 }]);
  await abandoned.flush();
  assert.ok(!text(abandoned.render()).includes("Stale result"));

  const playback = await mount();
  playback.reads.upload[0].resolve({ id: 11, title: "Authorized game", status: "ready", uploaded_at: "2026-12-15" });
  await playback.flush();
  assert.ok(text(playback.render()).includes("Loading video"));
  assert.ok(!text(playback.render()).includes("Video preview failed"));
  playback.reads.playback[0].reject(new Error("Storage unavailable"));
  await playback.flush();
  assert.ok(text(playback.render()).includes("Video preview failed"));
  playback.click("Retry video");
  await playback.flush();
  assert.equal(playback.reads.playback.length, 2);
  assert.equal(playback.reads.upload.length, 1, "Playback retry must not reload metadata");
  playback.reads.playback[1].resolve({ url: "synthetic-refreshed-film" });
  await playback.flush();
  assert.equal(nodes(playback.render(), (node) => node.type === "video")[0].props.src, "synthetic-refreshed-film");
  nodes(playback.render(), (node) => node.type === "video")[0].props.onError();
  await playback.flush();
  assert.equal(nodes(playback.render(), (node) => node.type === "video").length, 0);
  assert.ok(text(playback.render()).includes("Video preview failed"));
  playback.click("Retry video");
  await playback.flush();
  playback.reads.playback[2].resolve({ url: "synthetic-third-film" });
  await playback.flush();
  assert.equal(nodes(playback.render(), (node) => node.type === "video")[0].props.src, "synthetic-third-film");
  playback.close();

  for (const [failedPosition, replacementDuration, expectedPosition] of [
    [2700, 3600, 2700], [2700, 1800, 1800], [NaN, 3600, 1234],
    [Infinity, 3600, 1234], [-1, 3600, 1234],
  ]) {
    const resumed = await mount();
    await resumed.ready();
    const player = () => nodes(resumed.render(), (node) => node.type === "video")[0];
    player().props.ref.current.currentTime = 1234;
    player().props.onTimeUpdate();
    player().props.ref.current.currentTime = failedPosition;
    player().props.onError();
    await resumed.flush();
    resumed.click("Retry video");
    await resumed.flush();
    resumed.reads.playback[1].resolve({ url: "synthetic-position-recovery" });
    await resumed.flush();
    const replacement = { duration: replacementDuration, currentTime: 0 };
    player().props.ref.current = replacement;
    player().props.onLoadedMetadata();
    await resumed.flush();
    assert.equal(replacement.currentTime, expectedPosition,
      "Retry restores finite playback position, clamped to the replacement duration");
    assert.equal(resumed.reads.upload.length, 1);
    assert.equal(resumed.reads.create.length, 0);
    resumed.close();
  }

  const previewRecovery = await mount();
  await previewRecovery.ready();
  previewRecovery.reads.segments[0].resolve([{ id: 9, start_second: 30, end_second: 40 }]);
  await previewRecovery.flush();
  const previewPlayer = () => nodes(previewRecovery.render(), (node) => node.type === "video")[0];
  previewPlayer().props.ref.current.play = async () => {};
  previewRecovery.click("Preview");
  await previewRecovery.flush();
  previewPlayer().props.ref.current.currentTime = 35;
  previewPlayer().props.onError();
  await previewRecovery.flush();
  previewRecovery.click("Retry video");
  await previewRecovery.flush();
  previewRecovery.reads.playback[1].resolve({ url: "synthetic-preview-recovery" });
  await previewRecovery.flush();
  let pauses = 0;
  const previewReplacement = { duration: 3600, currentTime: 0, pause: () => { pauses += 1; } };
  previewPlayer().props.ref.current = previewReplacement;
  previewPlayer().props.onLoadedMetadata();
  await previewRecovery.flush();
  assert.equal(previewReplacement.currentTime, 35);
  previewReplacement.currentTime = 40;
  previewPlayer().props.onTimeUpdate();
  await previewRecovery.flush();
  assert.equal(pauses, 1, "The replacement player retains the preview stop boundary");
  previewPlayer().props.onTimeUpdate();
  assert.equal(pauses, 1, "A completed preview clears its boundary");
  previewRecovery.close();

  const importing = await mount();
  importing.reads.upload[0].resolve({ id: 11, title: "Authorized game", status: "importing", uploaded_at: "2026-12-15" });
  await importing.flush();
  assert.ok(!text(importing.render()).includes("Video preview failed"));
  assert.equal(importing.reads.playback.length, 0);
  importing.close();
  console.log("Film workspace: failure-isolation and recovery checks passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
