const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/auth/verify/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const output = ts.transpileModule(`${source}\nexport { Verify as TestedVerify };`, {
  fileName: filename,
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const element = (type, props) => ({ type, props: props || {} });
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node)
  ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);

async function mount(initialToken = "synthetic-a") {
  let token = initialToken;
  let active = true;
  let cursor = 0;
  const slots = [];
  const effects = [];
  const requests = [];
  const timers = new Map();
  const deadlines = new Map();
  const routes = [];
  let timerId = 0;
  const router = { push: (target) => routes.push(target) };
  const react = {
    Suspense: "fragment",
    useState(initial) {
      const index = cursor++;
      if (!(index in slots)) slots[index] = typeof initial === "function" ? initial() : initial;
      return [slots[index], (value) => {
        if (active) slots[index] = typeof value === "function" ? value(slots[index]) : value;
      }];
    },
    useRef(initial) { return react.useState(() => ({ current: initial }))[0]; },
    useEffect(effect, deps) {
      const index = cursor++;
      const previous = slots[index];
      if (!previous || deps.some((value, offset) => !Object.is(value, previous.deps[offset]))) {
        previous?.cleanup?.();
        slots[index] = { deps, effect };
        effects.push(() => { slots[index].cleanup = effect(); });
      }
    },
  };
  const subject = { exports: {} };
  const globals = {
    module: subject, exports: subject.exports, Error, DOMException, AbortController, process: { env: {} },
    setTimeout(callback, delay) { (delay === 30_000 ? deadlines : timers).set(++timerId, callback); return timerId; },
    clearTimeout(id) { timers.delete(id); deadlines.delete(id); },
    fetch(url, options) {
      let resolve;
      let reject;
      const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
      requests.push({ url, options, resolve, reject });
      return promise;
    },
    require(specifier) {
      if (specifier.endsWith("/lib/authRequest")) return auth;
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element };
      if (specifier === "next/navigation") return {
        useSearchParams: () => ({ get: () => token }), useRouter: () => router,
      };
      throw new Error(`Unexpected import ${specifier}`);
    },
  };
  const auth = require("./auth-vm.cjs")(globals);
  vm.runInNewContext(output, globals, { filename });
  const render = () => {
    cursor = 0;
    const tree = subject.exports.TestedVerify();
    for (const effect of effects.splice(0)) effect();
    return tree;
  };
  const flush = async () => {
    for (let turn = 0; turn < 30; turn += 1) { render(); await Promise.resolve(); }
    return render();
  };
  const close = () => {
    active = false;
    for (const slot of slots) slot?.cleanup?.();
  };
  await flush();
  return {
    requests, timers, deadlines, routes, render, flush, close,
    expire() { for (const callback of [...deadlines.values()]) callback(); },
    async navigate(nextToken) { token = nextToken; await flush(); },
    async settle(index, ok = true, payload = { detail: "Verified" }) {
      requests[index].resolve({ ok, json: async () => payload });
      return flush();
    },
    async replayEffects() {
      for (const slot of slots) {
        if (slot?.effect) { slot.cleanup?.(); slot.cleanup = slot.effect(); }
      }
      return flush();
    },
    runTimers() {
      const callbacks = [...timers.values()];
      timers.clear();
      for (const callback of callbacks) callback();
    },
  };
}

async function main() {
  let passed = 0;
  let failed = 0;
  const check = async (name, run, token) => {
    const harness = await mount(token);
    try { await run(harness); passed += 1; console.log(`PASS ${name}`); }
    catch (error) { failed += 1; console.error(`FAIL ${name}: ${error.message}`); }
    finally { harness.close(); }
  };
  for (const phase of ["headers", "success body", "error body"]) {
    await check(`stalled ${phase} settles without replaying a one-use token`, async (harness) => {
      let finishBody;
      if (phase !== "headers") {
        harness.requests[0].resolve({ ok: phase === "success body", json: () => new Promise((resolve) => { finishBody = resolve; }) });
        await harness.flush();
      }
      assert.equal(harness.deadlines.size, 1);
      harness.expire(); await harness.flush();
      assert.match(text(harness.render()), /took too long.*may have completed/);
      assert.match(text(harness.render()), /Go to sign in/);
      assert.equal(harness.deadlines.size, 0);
      assert.equal(harness.requests[0].options.signal.aborted, true);
      await harness.replayEffects();
      await harness.navigate("synthetic-b");
      await harness.navigate("synthetic-a");
      assert.equal(harness.requests.length, 2);
      assert.match(text(harness.render()), /took too long/);
      if (finishBody) finishBody({ detail: "Verified" });
      else await harness.settle(0);
      await harness.flush();
      assert.doesNotMatch(text(harness.render()), /Account verified/);
      assert.equal(harness.timers.size, 0);
      assert.equal(harness.routes.length, 0);
    });
  }
  await check("effect replay does not consume a one-use token twice", async (harness) => {
    await harness.replayEffects();
    assert.equal(harness.requests.length, 1);
    assert.match(text(await harness.settle(0)), /Account verified/);
    assert.equal(harness.timers.size, 1);
  });
  await check("late success cannot verify a different token", async (harness) => {
    await harness.navigate("synthetic-b");
    await harness.settle(0);
    assert.match(text(harness.render()), /Verifying your account/);
    assert.doesNotMatch(text(harness.render()), /Account verified/);
    assert.equal(harness.timers.size, 0);
  });
  await check("late failure cannot replace current token success", async (harness) => {
    await harness.navigate("synthetic-b");
    await harness.settle(1);
    harness.requests[0].reject(new Error("Old verification failure"));
    await harness.flush();
    assert.match(text(harness.render()), /Account verified/);
    assert.doesNotMatch(text(harness.render()), /Old verification failure/);
  });
  await check("unmounted success cannot schedule navigation", async (harness) => {
    harness.close();
    await harness.settle(0);
    assert.equal(harness.timers.size, 0);
    harness.runTimers();
    assert.equal(harness.routes.length, 0);
  });
  await check("unmount cancels an already scheduled redirect", async (harness) => {
    await harness.settle(0);
    harness.close();
    assert.equal(harness.timers.size, 0);
    harness.runTimers();
    assert.equal(harness.routes.length, 0);
  });
  await check("token change cancels old redirect and resets progress", async (harness) => {
    await harness.settle(0);
    await harness.navigate("synthetic-b");
    assert.equal(harness.timers.size, 0);
    assert.match(text(harness.render()), /Verifying your account/);
  });
  await check("same mounted token reuses its successful result", async (harness) => {
    await harness.settle(0);
    await harness.navigate("synthetic-b");
    await harness.navigate("synthetic-a");
    assert.equal(harness.requests.length, 2);
    assert.match(text(harness.render()), /Account verified/);
  });
  await check("missing token never sends a request", async (harness) => {
    assert.equal(harness.requests.length, 0);
    assert.match(text(harness.render()), /Missing verification token/);
  }, null);
  await check("normal success redirects to sign in exactly once", async (harness) => {
    await harness.settle(0);
    assert.equal(harness.requests.length, 1);
    assert.equal(harness.timers.size, 1);
    harness.runTimers();
    assert.deepEqual(harness.routes, ["/auth/login"]);
  });
  await check("ordinary verification errors remain readable without redirects", async (harness) => {
    await harness.settle(0, false, { detail: "Invalid verification token" });
    assert.match(text(harness.render()), /Invalid verification token/);
    assert.equal(harness.timers.size, 0);
  });
  await check("structured errors use a readable fallback", async (harness) => {
    await harness.settle(0, false, { detail: [{ msg: "Synthetic validation error" }] });
    assert.match(text(harness.render()), /Verification failed. Please try again/);
    assert.doesNotMatch(text(harness.render()), /object Object/);
    assert.equal(harness.timers.size, 0);
  });
  await check("non-JSON errors use a readable fallback", async (harness) => {
    harness.requests[0].resolve({ ok: false, json: async () => { throw new Error("Synthetic parse error"); } });
    await harness.flush();
    assert.match(text(harness.render()), /Verification failed. Please try again/);
    assert.doesNotMatch(text(harness.render()), /Synthetic parse error/);
    assert.equal(harness.timers.size, 0);
  });
  console.log(`${passed} verification checks passed; ${failed} failed (actual TSX, mocked hooks/fetch; no network).`);
  process.exitCode = failed ? 1 : 0;
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
