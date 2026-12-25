const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const waitFor = async predicate => {
  const deadline = Date.now() + 5000;
  while (!predicate()) {
    assert.ok(Date.now() < deadline, "Timed out waiting for persisted intent preparation");
    await new Promise(resolve => setImmediate(resolve));
  }
};

const filename = process.argv[2] || path.resolve(__dirname, "../app/dashboard/film/[uploadId]/review/page.tsx");
const source = fs.readFileSync(filename, "utf8");
const output = ts.transpileModule(source + "\nexport { ReviewScope };", {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const element = (type, props, key) => ({ type, props: props || {}, key });
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node)
  ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);
function buttons(node) {
  if (!node || typeof node !== "object") return [];
  if (Array.isArray(node)) return node.flatMap(buttons);
  return [...(node.type === "button" ? [node] : []), ...buttons(node.props.children)];
}
function deferred(args) {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject, args };
}
async function mount(actualApi = false, stalledBody = false, scope = {}) {
  const props = { uploadId: 11, teamId: 4, teamParam: "4", mockOnly: false, ...scope };
  const token = scope.token || "synthetic-token";
  const slots = [], effects = [], intervals = new Map(), reads = [], writes = [];
  const timeouts = new Map(), modules = new Map();
  let cursor = 0, timer = 0, unmounted = false, abandonedUpdates = 0;
  const changed = (previous, deps) => !previous || deps.some((value, index) => !Object.is(value, previous.deps[index]));
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!(index in slots)) slots[index] = typeof initial === "function" ? initial() : initial;
      return [slots[index], (value) => {
        if (unmounted) abandonedUpdates++;
        slots[index] = typeof value === "function" ? value(slots[index]) : value;
      }];
    },
    useRef(initial) { return react.useState(() => ({ current: initial }))[0]; },
    useMemo(factory, deps) {
      const index = cursor++;
      if (changed(slots[index], deps)) slots[index] = { deps, value: factory() };
      return slots[index].value;
    },
    useCallback(callback, deps) { return react.useMemo(() => callback, deps); },
    useEffect(effect, deps) {
      const index = cursor++;
      if (changed(slots[index], deps)) {
        slots[index]?.cleanup?.();
        slots[index] = { deps };
        effects.push(() => { slots[index].cleanup = effect(); });
      }
    },
  };
  const request = (queue) => (...args) => {
    const pending = deferred(args);
    queue.push(pending);
    return pending.promise;
  };
  const router = { push() { throw new Error("Unexpected redirect"); } };
  function loadApi(relative) {
    if (modules.has(relative)) return modules.get(relative);
    const loaded = { exports: {} };
    modules.set(relative, loaded.exports);
    const apiSource = fs.readFileSync(path.resolve(__dirname, "..", "lib", `${relative}.ts`), "utf8");
    vm.runInNewContext(ts.transpileModule(apiSource, {
      compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
    }).outputText, {
      module: loaded, exports: loaded.exports, Error, DOMException, AbortController,
      process: { env: { NODE_ENV: "production" } },
      setTimeout(callback, delay) { assert.equal(delay, 30_000); timeouts.set(++timer, callback); return timer; },
      clearTimeout(id) { timeouts.delete(id); },
      fetch(url, options) {
        const pending = deferred([url, options]);
        (options.method === "POST" ? writes : reads).push(pending);
        return stalledBody && options.method === "POST"
          ? Promise.resolve({ ok: true, json: () => pending.promise })
          : pending.promise.then((body) => ({ ok: true, json: async () => body }));
      },
      require(specifier) {
        if (specifier === "./reviewMock") return {};
        return loadApi(specifier.replace(/^\.\//, ""));
      },
    });
    return loaded.exports;
  }
  const subject = { exports: {} };
  vm.runInNewContext(output, {
    crypto: require("node:crypto").webcrypto,
    module: subject, exports: subject.exports, Error,
    process: { env: { NODE_ENV: "production" } },
    window: { localStorage: { getItem: () => token }, addEventListener() {}, removeEventListener() {} },
    setInterval(callback) { intervals.set(++timer, callback); return timer; },
    clearInterval(id) { intervals.delete(id); },
    require(specifier) {
      if (specifier === "@/lib/correctionIntent") return require("./correction-intent-vm.cjs")();
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element, Fragment: "fragment" };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "next/navigation") return {
        useRouter: () => router,
        useParams: () => ({ uploadId: String(props.uploadId) }),
        useSearchParams: () => ({ get: (name) => name === "team" ? props.teamParam : null }),
      };
      if (specifier.startsWith("@/components/")) return {};
      if (specifier === "@/lib/teamApi") return { fetchFilmPlaybackUrl: async () => ({ url: "synthetic-film" }) };
      if (specifier === "@/lib/reviewApi") return actualApi ? loadApi("reviewApi") : {
        fetchReviewEvents: request(reads), rerunReviewEvents: request(writes), isUsingMock: () => false,
        addReviewShot: request(writes), addReviewPlay: request(writes), swapReviewTeams: request(writes),
        playCoverage: () => ({ rebounds: "unavailable", turnovers: "unavailable" }),
        boxScore: () => ({ valley: {}, opponent: {} }),
      };
      throw new Error(`Unexpected import ${specifier}`);
    },
  });
  function render() {
    cursor = 0;
    const tree = subject.exports.ReviewScope(props);
    for (const effect of effects.splice(0)) effect();
    return tree;
  }
  async function flush() {
    for (let turn = 0; turn < 12; turn++) { render(); await Promise.resolve(); }
    return render();
  }
  await flush();
  return {
    reads, writes, intervals, render, flush,
    parent: () => subject.exports.default(),
    expire() { for (const callback of [...timeouts.values()]) callback(); },
    timeoutCount: () => timeouts.size,
    retry() { buttons(render()).find((node) => /finding shots again|Find shots now/.test(text(node))).props.onClick(); },
    async failed() { reads[0].resolve({ status: "failed", events: [], plays: [] }); await flush(); },
    unmount() { unmounted = true; for (const slot of slots) slot?.cleanup?.(); },
    abandonedUpdates: () => abandonedUpdates,
  };
}
async function main() {
  for (const label of [/Add shot here/, /Wrong team labels/]) {
    const intent = await mount();
    intent.reads[0].resolve({ status: "ready", events: [], plays: [] });
    await intent.flush();
    const click = () => buttons(intent.render()).find(node => label.test(text(node))).props.onClick();
    const duplicate = buttons(intent.render()).find(node => label.test(text(node))).props.onClick;
    const first = click();
    duplicate();
    await waitFor(() => intent.writes.length === 1);
    assert.equal(intent.writes.length, 1, "Duplicate submission remains locked");
    const getId = write => typeof write.args[3] === "string" ? write.args[3] : write.args[3].client_request_id;
    const id = getId(intent.writes[0]);
    assert.match(id, /^[0-9a-f-]{36}$/);
    intent.writes[0].reject(new Error("Confirmation lost"));
    await first;
    await intent.flush();
    assert.equal(intent.writes.length, 1, "No automatic replay");
    const retry = click();
    await waitFor(() => intent.writes.length === 2);
    assert.equal(getId(intent.writes[1]), id, "Deliberate ambiguous retry reuses UUID");
    intent.writes[1].resolve(label.test("Add shot here") ? { id: 9, t: 0, team: "valley", shot_type: "fg_unknown", made: false } : { status: "ready", events: [], plays: [] });
    await retry;
    await intent.flush();
    const next = click();
    await waitFor(() => intent.writes.length === 3);
    assert.notEqual(getId(intent.writes[2]), id, "Acknowledgment retires UUID");
    intent.writes[2].reject(new Error("Done"));
    await next;
    await intent.flush();
    intent.unmount();
  }
  for (const transition of [
    { name: "team", scope: { teamId: 8, teamParam: "8" }, args: ["synthetic-token", 8, 11], keyed: true },
    { name: "upload", scope: { uploadId: 22 }, args: ["synthetic-token", 4, 22], keyed: true },
    { name: "token after explicit remount", scope: { token: "replacement-token" }, args: ["replacement-token", 4, 11], keyed: false },
  ]) {
    for (const phase of ["loading", "rerun"]) {
      for (const failure of [false, true]) {
        const previous = await mount();
        if (phase === "rerun") {
          await previous.failed();
          previous.retry();
        }
        const pending = phase === "loading" ? previous.reads[0] : previous.writes[0];
        const previousKey = previous.parent().key;
        previous.unmount();
        const current = await mount(false, false, transition.scope);
        assert.equal(previousKey === current.parent().key, !transition.keyed,
          `${transition.name}: actual parent key only changes for route scope`);
        assert.deepEqual(current.reads[0].args, transition.args);
        assert.match(text(current.render()), /Loading shots/);
        if (failure) pending.reject(new Error("Stale scope failure"));
        else pending.resolve({ status: "pending", events: [], plays: [] });
        await current.flush();
        assert.equal(previous.abandonedUpdates(), 0, `${transition.name}/${phase}: no late state setters`);
        assert.equal(previous.reads.length, 1, "Old rerun must not start reconciliation after cleanup");
        assert.equal(previous.intervals.size, 0);
        assert.equal(current.reads.length, 1);
        assert.equal(current.writes.length, 0);
        assert.match(text(current.render()), /Loading shots/);
        assert.doesNotMatch(text(current.render()), /Stale scope failure|AIM is still working/);
        current.reads[0].resolve({ status: "failed", events: [], plays: [] });
        await current.flush();
        current.retry();
        current.retry();
        assert.equal(current.writes.length, 1, "Replacement scope has an independent duplicate lock");
        assert.deepEqual(current.writes[0].args, transition.args);
        current.unmount();
        current.writes[0].resolve({ status: "pending", events: [], plays: [] });
        for (let turn = 0; turn < 12; turn++) await Promise.resolve();
        assert.equal(current.abandonedUpdates(), 0);
      }
    }
  }
  for (const stalledBody of [false, true]) {
    const actual = await mount(true, stalledBody);
    const saved = { pts: 12, pts_known: 12, point_coverage: "complete", fg_value_coverage: "complete", fgm: 6, fga: 8, fg3m: 0, fg3a: 0 };
    const retained = (status, line = saved) => ({ status, events: [{ id: 1, team: "valley", shot_type: "fg2", point_value_source: "manual", made: true, status: "fixed", t: 2 }], plays: [], box_score: { valley: line, opponent: line } });
    const score = (node) => {
      if (!node || typeof node !== "object") return undefined;
      if (Array.isArray(node)) return node.map(score).find(Boolean);
      return node.type?.name === "BoxScore" ? node.props.valley : score(node.props.children);
    };
    actual.reads[0].resolve(retained("failed"));
    let rendered = await actual.flush();
    assert.equal(score(rendered).pts, 12, "Failed rerun retains backend score");
    assert.match(text(rendered), /Processing failed/);
    buttons(rendered).find((node) => text(node) === "Retry processing").props.onClick();
    await actual.flush();
    assert.equal(actual.writes.length, 1);
    assert.equal(actual.writes[0].args[1].method, "POST");
    assert.match(actual.writes[0].args[0], /teams\/4\/film\/11\/events\/rerun$/);
    actual.expire();
    rendered = await actual.flush();
    assert.match(text(rendered), /took too long.*Checking the latest analysis state/);
    assert.equal(actual.timeoutCount(), 0);
    assert.equal(actual.writes[0].args[1].signal.aborted, true);
    assert.equal(actual.reads.length, 2, "Timeout releases saving lock and reconciles GET");
    actual.reads[1].resolve(retained("pending"));
    rendered = await actual.flush();
    assert.equal(score(rendered).pts, 12, "Pending rerun retains backend score");
    assert.equal(score(rendered).point_coverage, "complete");
    assert.equal(score(rendered).fg_value_coverage, "complete");
    assert.match(text(rendered), /Processing is in progress/);
    assert.equal(actual.intervals.size, 1);
    for (const callback of actual.intervals.values()) callback();
    assert.equal(actual.reads.length, 3, "Polling resumes after ambiguous timeout");
    actual.reads[2].resolve(retained("failed", { ...saved, pts: null, pts_known: undefined, point_coverage: "unavailable", fg_value_coverage: "unavailable" }));
    rendered = await actual.flush();
    assert.equal(score(rendered).pts, null, "Absent backend points stay unavailable");
    assert.equal(score(rendered).pts_known, undefined);
    actual.writes[0].resolve(retained("ready"));
    await actual.flush();
    assert.equal(score(actual.render()).pts, null, "Late POST response cannot replace reconciled state");
    assert.equal(actual.writes.length, 1, "Timeout must never replay POST");
    actual.unmount();
  }
  const probe = await mount();
  await probe.failed();
  probe.retry();
  probe.retry();
  assert.equal(probe.writes.length, 1);
  assert.deepEqual(probe.writes[0].args, ["synthetic-token", 4, 11]);
  probe.writes[0].reject(new Error("Response lost"));
  let tree = await probe.flush();
  assert.equal(probe.reads.length, 2, "Lost POST response must reconcile with GET");
  assert.match(text(tree), /Response lost.*Checking the latest analysis state/);
  probe.reads[1].resolve({ status: "pending", events: [], plays: [] });
  tree = await probe.flush();
  assert.match(text(tree), /AIM is still working/);
  assert.equal(probe.intervals.size, 1);
  for (const callback of probe.intervals.values()) callback();
  probe.reads[2].resolve({ status: "ready", events: [], plays: [] });
  await probe.flush();
  assert.equal(probe.intervals.size, 0);
  assert.equal(probe.writes.length, 1, "Reconciliation must not repeat the POST");
  probe.unmount();

  const success = await mount();
  await success.failed();
  success.retry();
  success.writes[0].resolve({ status: "pending", events: [], plays: [] });
  await success.flush();
  assert.equal(success.reads.length, 2, "Accepted attempts also refresh authoritative state");
  success.reads[1].reject(new Error("Refresh unavailable"));
  tree = await success.flush();
  assert.match(text(tree), /Refresh unavailable/);
  assert.match(text(tree), /AIM is still working/);
  assert.equal(success.intervals.size, 1);
  success.unmount();

  for (const failed of [false, true]) {
    const abandoned = await mount();
    await abandoned.failed();
    abandoned.retry();
    abandoned.unmount();
    if (failed) abandoned.writes[0].reject(new Error("Late failure"));
    else abandoned.writes[0].resolve({ status: "pending", events: [], plays: [] });
    for (let turn = 0; turn < 12; turn++) await Promise.resolve();
    assert.equal(abandoned.abandonedUpdates(), 0);
    assert.equal(abandoned.reads.length, 1);
    assert.equal(abandoned.intervals.size, 0);
  }
  console.log("Review recovery checks passed: team/upload keyed replacement, explicit token remount, loading/rerun late success/failure, scoped duplicate lock, lost-response GET, polling, refresh failure, cleanup. Parent key evaluated; React reconciliation not simulated. No browser or network.");
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
