const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const element = (type, props) => ({ type, props: props || {} });
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node)
  ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);
function nodes(node, predicate) {
  if (!node || typeof node !== "object") return [];
  if (Array.isArray(node)) return node.flatMap((child) => nodes(child, predicate));
  return [...(predicate(node) ? [node] : []), ...nodes(node.props.children, predicate)];
}

async function mount(mode) {
  const filename = path.resolve(__dirname, `../app/auth/${mode}/page.tsx`);
  const source = fs.readFileSync((mode === "login" ? process.argv[2] : process.argv[3]) || filename, "utf8");
  const output = ts.transpileModule(source, {
    fileName: filename,
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  let active = true;
  let cursor = 0;
  let timerId = 0;
  const slots = [];
  const effects = [];
  const requests = [];
  const timers = new Map();
  const routes = [];
  const writes = [];
  const router = { push: (target) => routes.push(target) };
  const react = {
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
        slots[index] = { deps };
        effects.push(() => { slots[index].cleanup = effect(); });
      }
    },
  };
  const subject = { exports: {} };
  const globals = {
    module: subject, exports: subject.exports, Error, DOMException, AbortController, URLSearchParams,
    process: { env: {} }, window: { localStorage: { setItem: (key, value) => writes.push({ key, value }) } },
    setTimeout(callback) { timers.set(++timerId, callback); return timerId; },
    clearTimeout(id) { timers.delete(id); },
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
      if (specifier === "next/navigation") return { useRouter: () => router };
      if (specifier === "next/image") return { default: "img" };
      if (specifier === "next/link") return { default: "a" };
      throw new Error(`Unexpected import ${specifier}`);
    },
  };
  const auth = require("./auth-vm.cjs")(globals);
  vm.runInNewContext(output, globals, { filename });
  const render = () => {
    cursor = 0;
    const tree = subject.exports.default();
    for (const effect of effects.splice(0)) effect();
    return tree;
  };
  const flush = async () => {
    for (let turn = 0; turn < 30; turn += 1) { render(); await Promise.resolve(); }
    return render();
  };
  const submit = () => nodes(render(), (node) => node.type === "form")[0].props.onSubmit({ preventDefault() {} });
  const close = () => {
    active = false;
    for (const slot of slots) slot?.cleanup?.();
  };
  await flush();
  for (const input of nodes(render(), (node) => node.type === "input")) {
    input.props.onChange({ target: { value: input.props.type === "email" ? "synthetic@example.invalid"
      : input.props.type === "password" ? "synthetic-not-a-secret" : "Synthetic Coach" } });
  }
  await flush();
  return {
    requests, timers, writes, routes, render, flush, submit, close,
    async settle(index, ok = true, payload = { access_token: "synthetic-access-token" }) {
      requests[index].resolve({ ok, json: async () => payload });
      return flush();
    },
    runTimers() { const callbacks = [...timers.values()]; timers.clear(); for (const callback of callbacks) callback(); },
  };
}

async function main() {
  let passed = 0;
  let failed = 0;
  const check = async (mode, name, run) => {
    const harness = await mount(mode);
    try { await run(harness); passed += 1; console.log(`PASS ${mode}: ${name}`); }
    catch (error) { failed += 1; console.error(`FAIL ${mode}: ${name}: ${error.message}`); }
    finally { harness.close(); }
  };
  for (const mode of ["login", "register"]) {
    for (const phase of ["headers", "success body", "error body"]) {
      await check(mode, `stalled ${phase} unlocks only deliberate retry and ignores late success`, async (harness) => {
        void harness.submit();
        let finishBody;
        if (phase !== "headers") {
          harness.requests[0].resolve({ ok: phase === "success body", json: () => new Promise((resolve) => { finishBody = resolve; }) });
          await harness.flush();
        }
        assert.equal(harness.timers.size, 1);
        harness.runTimers();
        await harness.flush();
        assert.match(text(harness.render()), /took too long.*may have completed/);
        assert.equal(harness.requests.length, 1);
        assert.equal(harness.requests[0].options.signal.aborted, true);
        assert.equal(harness.timers.size, 0);
        assert.ok(nodes(harness.render(), (node) => node.type === "input").every((field) => !field.props.disabled));
        void harness.submit(); void harness.submit();
        assert.equal(harness.requests.length, 2);
        if (finishBody) finishBody({ access_token: "late-token" });
        else await harness.settle(0);
        await harness.flush();
        assert.equal(harness.writes.length, 0);
        assert.equal(harness.routes.length, 0);
        await harness.settle(1);
        assert.equal(harness.timers.size, 1);
        harness.runTimers();
        assert.deepEqual(harness.routes, [mode === "login" ? "/dashboard" : "/auth/login"]);
      });
    }
    await check(mode, "same-turn duplicate submission sends one request", async (harness) => {
      void harness.submit(); void harness.submit();
      assert.equal(harness.requests.length, 1);
    });
    await check(mode, "success stays locked until redirect", async (harness) => {
      void harness.submit(); await harness.settle(0); void harness.submit();
      assert.equal(harness.requests.length, 1);
      assert.equal(nodes(harness.render(), (node) => node.type === "button")[0].props.disabled, true);
    });
    await check(mode, "failure permits a deliberate retry without losing fields", async (harness) => {
      void harness.submit(); await harness.settle(0, false, { detail: "Synthetic rejection" });
      assert.match(text(harness.render()), /Synthetic rejection/);
      const fields = nodes(harness.render(), (node) => node.type === "input");
      assert.equal(fields.find((field) => field.props.type === "email").props.value, "synthetic@example.invalid");
      void harness.submit(); assert.equal(harness.requests.length, 2);
      await harness.settle(1); assert.equal(harness.timers.size, 1);
    });
    await check(mode, "late success after unmount cannot write credentials or redirect", async (harness) => {
      void harness.submit(); harness.close(); await harness.settle(0);
      assert.equal(harness.writes.length, 0);
      assert.equal(harness.timers.size, 0);
      assert.equal(harness.requests[0].options.signal?.aborted, true);
    });
    await check(mode, "unmount clears a queued successful redirect", async (harness) => {
      void harness.submit(); await harness.settle(0); harness.close();
      assert.equal(harness.timers.size, 0);
      harness.runTimers(); assert.equal(harness.routes.length, 0);
    });
    await check(mode, "ordinary successful submission retains its destination", async (harness) => {
      void harness.submit(); await harness.settle(0); harness.runTimers();
      assert.deepEqual(harness.routes, [mode === "login" ? "/dashboard" : "/auth/login"]);
      assert.equal(harness.writes.length, mode === "login" ? 1 : 0);
      if (mode === "login") assert.deepEqual(harness.writes, [{ key: "aim_access_token", value: "synthetic-access-token" }]);
    });
    await check(mode, "pending fields lock and failed fields unlock", async (harness) => {
      void harness.submit();
      assert.ok(nodes(harness.render(), (node) => node.type === "input").every((field) => field.props.disabled));
      await harness.settle(0, false, { detail: "Synthetic rejection" });
      assert.ok(nodes(harness.render(), (node) => node.type === "input").every((field) => !field.props.disabled));
    });
    await check(mode, "structured errors use readable retry feedback", async (harness) => {
      void harness.submit(); await harness.settle(0, false, { detail: [{ msg: "Synthetic validation error" }] });
      assert.match(text(harness.render()), /Please try again/);
      assert.doesNotMatch(text(harness.render()), /object Object/);
      assert.equal(harness.timers.size, 0);
    });
  }
  await check("login", "invalid token payloads never become stored credentials", async (harness) => {
    for (const token of [{ invalid: true }, true, "", "  ", null, 0]) {
      void harness.submit(); await harness.settle(harness.requests.length - 1, true, { access_token: token });
      assert.equal(harness.writes.length, 0);
      assert.equal(harness.timers.size, 0);
      assert.match(text(harness.render()), /access token/);
    }
  });
  console.log(`${passed} auth submission checks passed; ${failed} failed (actual TSX, mocked hooks/fetch; no network).`);
  process.exitCode = failed ? 1 : 0;
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
