const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = process.argv[2] || path.resolve(__dirname, "../app/dashboard/film/[uploadId]/review/page.tsx");
const source = fs.readFileSync(filename, "utf8");
const output = ts.transpileModule(source + "\nexport { ReviewScope };", {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const element = (type, props) => ({ type, props: props || {} });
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
async function mount() {
  const slots = [], effects = [], intervals = new Map(), reads = [], writes = [];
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
  const subject = { exports: {} };
  vm.runInNewContext(output, {
    module: subject, exports: subject.exports, Error,
    window: { localStorage: { getItem: () => "synthetic-token" }, addEventListener() {}, removeEventListener() {} },
    setInterval(callback) { intervals.set(++timer, callback); return timer; },
    clearInterval(id) { intervals.delete(id); },
    require(specifier) {
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element, Fragment: "fragment" };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "next/navigation") return { useRouter: () => router };
      if (specifier.startsWith("@/components/")) return {};
      if (specifier === "@/lib/teamApi") return { fetchFilmPlaybackUrl: async () => ({ url: "synthetic-film" }) };
      if (specifier === "@/lib/reviewApi") return {
        fetchReviewEvents: request(reads), rerunReviewEvents: request(writes), isUsingMock: () => false,
        playCoverage: () => ({ rebounds: "unavailable", turnovers: "unavailable" }),
        boxScore: () => ({ valley: {}, opponent: {} }),
      };
      throw new Error(`Unexpected import ${specifier}`);
    },
  });
  function render() {
    cursor = 0;
    const tree = subject.exports.ReviewScope({ uploadId: 11, teamId: 4, teamParam: "4", mockOnly: false });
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
    retry() { buttons(render()).find((node) => /finding shots again|Find shots now/.test(text(node))).props.onClick(); },
    async failed() { reads[0].resolve({ status: "failed", events: [], plays: [] }); await flush(); },
    unmount() { unmounted = true; for (const slot of slots) slot?.cleanup?.(); },
    abandonedUpdates: () => abandonedUpdates,
  };
}
async function main() {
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
  console.log("Review recovery checks passed: scoped duplicate lock, lost-response GET, polling, refresh failure, cleanup. No browser or network.");
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
