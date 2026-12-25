const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const handlers = new Map();
const setup = [];
function visit(node) {
  if (ts.isVariableStatement(node) && node.declarationList.declarations.some((declaration) =>
    ["createTeamScope", "createTeamPending", "createTeamDraft", "latestCreateTeam", "createTeamIntent"].includes(declaration.name.getText(parsed)))) setup.push(node.getText(parsed));
  if (ts.isExpressionStatement(node) && /^(useEffect|useLayoutEffect)\(/.test(node.getText(parsed)) && node.getText(parsed).includes("[createTeamScope, createTeamDraft]")) setup.push(node.getText(parsed));
  if (ts.isVariableDeclaration(node) && ["handleCreateTeam", "handleTeamJoin", "handleCreateInvite"].includes(node.name.getText(parsed))) {
    handlers.set(node.name.getText(parsed), node.initializer.getText(parsed));
  }
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.equal(handlers.size, 3);
const output = ts.transpileModule(`globalThis.render = () => { ${setup.join("\n")} globalThis.handlers = {${[...handlers].map(([name, callback]) => `${name}: ${callback}`).join(",")}} };`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount({ deferPassiveEffects = false } = {}) {
  const state = { Teams: [], TeamsRefreshRevision: 0, CreateForm: { name: "New team", level: "Varsity", season: "2026" } };
  const requests = [];
  const hooks = [];
  const layoutEffects = [];
  const passiveEffects = [];
  let hookIndex = 0;
  const context = {
    crypto: require("node:crypto"),
    useRef(value) { const index = hookIndex++; return hooks[index] ??= { current: value }; },
    useMemo(factory, deps) {
      const index = hookIndex++;
      if (!hooks[index] || deps.some((value, position) => value !== hooks[index].deps[position])) hooks[index] = { deps, value: factory() };
      return hooks[index].value;
    },
    useEffect(callback, deps) {
      const index = hookIndex++;
      if (!hooks[index] || deps.some((value, position) => value !== hooks[index][position])) { hooks[index] = deps; passiveEffects.push(callback); }
    },
    useLayoutEffect(callback, deps) {
      const index = hookIndex++;
      if (!hooks[index] || deps.some((value, position) => value !== hooks[index][position])) { hooks[index] = deps; layoutEffects.push(callback); }
    },
    Error, Number, authToken: "synthetic-token", teamCode: "CODE", inviteTeamId: 7,
    createForm: state.CreateForm,
    teamActionsActive: { current: true },
    joinTeamPending: { current: false }, invitePending: { current: false },
    router: { push() { throw new Error("Unexpected redirect"); } },
    FormData: class { get(name) { return name === "expires" ? "24" : "2"; } },
  };
  let storedToken;
  context.window = { localStorage: {
    getItem(key) {
      assert.equal(key, "aim_access_token");
      return storedToken === undefined ? context.authToken : storedToken;
    },
    setItem(key, value) {
      assert.equal(key, "aim_access_token");
      storedToken = value;
    },
    removeItem(key) {
      assert.equal(key, "aim_access_token");
      storedToken = null;
    },
  } };
  for (const name of ["Teams", "CreateForm", "CreateStatus", "TeamsError", "TeamMessage", "TeamCode", "JoinStatus",
    "InviteStatus", "InviteResult", "InviteMessage", "TeamsRefreshRevision"]) {
    context[`set${name}`] = (value) => { state[name] = typeof value === "function" ? value(state[name]) : value; };
  }
  for (const name of ["createTeam", "joinTeam", "createInvite"]) {
    context[name] = (...args) => {
      const pending = { ...deferred(), name, args };
      requests.push(pending);
      return pending.promise;
    };
  }
  vm.runInNewContext(output, context, { filename });
  const render = () => {
    hookIndex = 0;
    context.createForm = state.CreateForm;
    context.render();
    while (layoutEffects.length) layoutEffects.shift()();
    if (!deferPassiveEffects) while (passiveEffects.length) passiveEffects.shift()();
  };
  render();
  const event = () => ({ preventDefault() {}, currentTarget: {} });
  return { state, context, requests, render, submit: (name) => context.handlers[name](event()) };
}

(async () => {
  let checks = 0;
  const actions = [
    ["handleCreateTeam", "createTeam", { id: 8, team: { name: "New team" } }],
    ["handleTeamJoin", "joinTeam", { id: 8, role: "member", team: { name: "Joined team" } }],
    ["handleCreateInvite", "createInvite", { code: "NEW_CODE", role: "member" }],
  ];
  for (const [handler, requestName, result] of actions) {
    for (const token of [null, "replacement-token"]) {
      const changeToken = (harness) => {
        const storage = harness.context.window.localStorage;
        if (token === null) storage.removeItem("aim_access_token");
        else storage.setItem("aim_access_token", token);
      };
      for (const failure of [false, true]) {
        const signedOut = mount();
        const pending = signedOut.submit(handler);
        changeToken(signedOut);
        const before = JSON.stringify(signedOut.state);
        if (failure) signedOut.requests[0].reject(new Error("Stale account failure"));
        else signedOut.requests[0].resolve(result);
        await pending;
        assert.equal(JSON.stringify(signedOut.state), before,
          `${handler}: stored token ${token}, failure ${failure} must not publish state`);
        checks++;
      }
      const stale = mount();
      const before = JSON.stringify(stale.state);
      changeToken(stale);
      await stale.submit(handler);
      assert.equal(stale.requests.length, 0, `${handler}: stale stored token must not send`);
      assert.equal(JSON.stringify(stale.state), before, `${handler}: stale invocation must not publish state`);
      checks++;
    }
    const harness = mount();
    const first = harness.submit(handler), second = harness.submit(handler);
    assert.equal(harness.requests.length, 1, `${handler}: same-turn duplicate must not send a second request`);
    assert.equal(harness.requests[0].name, requestName);
    harness.requests[0].resolve(result);
    await Promise.all([first, second]);
    if (requestName !== "createInvite") {
      assert.equal(harness.state.Teams.length, 1);
      assert.equal(harness.state.TeamsRefreshRevision, 1);
    }
    else assert.equal(harness.state.InviteResult.code, "NEW_CODE");
    checks++;

    const failed = mount();
    const pending = failed.submit(handler);
    failed.requests[0].reject(new Error("Temporary failure"));
    await pending;
    if (requestName !== "createInvite") {
      assert.equal(failed.state.TeamsRefreshRevision, 1,
        `${handler}: an ambiguous response must trigger read-only membership reconciliation`);
      assert.equal(failed.requests.length, 1, "Reconciliation must not replay the mutation");
    }
    const retry = failed.submit(handler);
    assert.equal(failed.requests.length, 2, `${handler}: failure must release the retry lock`);
    assert.equal(failed.state.CreateForm.name, "New team");
    failed.requests[1].resolve(result);
    await retry;
    checks++;

    const abandoned = mount();
    const stale = abandoned.submit(handler);
    abandoned.context.teamActionsActive.current = false;
    const stateBefore = JSON.stringify(abandoned.state);
    abandoned.requests[0].resolve(result);
    await stale;
    assert.equal(JSON.stringify(abandoned.state), stateBefore, `${handler}: unmounted response must not change state`);
    checks++;

    const rejected = mount();
    const staleFailure = rejected.submit(handler);
    rejected.context.teamActionsActive.current = false;
    const beforeFailure = JSON.stringify(rejected.state);
    rejected.requests[0].reject(new Error("Late failure"));
    await staleFailure;
    assert.equal(JSON.stringify(rejected.state), beforeFailure, `${handler}: unmounted error must not change state`);
    checks++;
  }
  const membership = { id: 8, team: { name: "New team" } };
  const requestId = (harness, index) => harness.requests[index].args[1].client_request_id;
  const identity = mount();
  const ambiguous = identity.submit("handleCreateTeam");
  const originalId = requestId(identity, 0);
  assert.match(originalId, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i);
  identity.requests[0].reject(new Error("Response lost"));
  await ambiguous;
  identity.render();
  const retry = identity.submit("handleCreateTeam");
  assert.equal(requestId(identity, 1), originalId);
  identity.requests[1].resolve(membership);
  await retry;
  identity.state.CreateForm = { name: "New team", level: "Varsity", season: "2026" };
  identity.render();
  const next = identity.submit("handleCreateTeam");
  assert.notEqual(requestId(identity, 2), originalId, "Confirmed success retires identity even for identical payload");
  identity.requests[2].resolve(membership);
  await next;
  checks++;

  for (const field of ["name", "level", "season"]) {
    const changed = mount();
    const first = changed.submit("handleCreateTeam");
    changed.requests[0].reject(new Error("Response lost"));
    await first;
    changed.state.CreateForm = { ...changed.state.CreateForm, [field]: "Changed" };
    changed.render();
    const second = changed.submit("handleCreateTeam");
    assert.notEqual(requestId(changed, 0), requestId(changed, 1), `${field}: changed payload needs fresh identity`);
    changed.requests[1].resolve(membership);
    await second;
    checks++;
  }

  const newer = mount();
  const late = newer.submit("handleCreateTeam");
  newer.state.CreateForm = { ...newer.state.CreateForm, name: "Newer draft" };
  newer.render();
  newer.requests[0].resolve(membership);
  await late;
  assert.equal(newer.state.CreateForm.name, "Newer draft", "Late success preserves newer draft");
  checks++;

  for (const [deferPassiveEffects, failure] of [[false, false], [false, true], [true, false], [true, true]]) {
    const scoped = mount({ deferPassiveEffects });
    const old = scoped.submit("handleCreateTeam");
    scoped.context.authToken = "other-account-token";
    scoped.render();
    const before = JSON.stringify(scoped.state);
    if (failure) scoped.requests[0].reject(new Error("Old account failure"));
    else scoped.requests[0].resolve(membership);
    await old;
    assert.equal(JSON.stringify(scoped.state), before, "Old scope response must not update current account");
    scoped.context.authToken = "synthetic-token";
    scoped.render();
    const fresh = scoped.submit("handleCreateTeam");
    assert.notEqual(requestId(scoped, 0), requestId(scoped, 1), "Switching away and back retires identity");
    scoped.requests[1].resolve(membership);
    await fresh;
    checks++;
  }
  for (const oldFailure of [false, true]) {
    const scopedPending = mount({ deferPassiveEffects: true });
    const oldRequest = scopedPending.submit("handleCreateTeam");
    scopedPending.context.authToken = "replacement-account";
    scopedPending.render();
    const newRequest = scopedPending.submit("handleCreateTeam");
    assert.equal(scopedPending.requests.length, 2, "An unresolved old-account request cannot block the new account");
    if (oldFailure) scopedPending.requests[0].reject(new Error("Old request failed"));
    else scopedPending.requests[0].resolve(membership);
    await oldRequest;
    await scopedPending.submit("handleCreateTeam");
    assert.equal(scopedPending.requests.length, 2, "Old cleanup cannot release the new account's submission lock");
    assert.equal(scopedPending.state.Teams.length, 0);
    assert.equal(scopedPending.state.CreateStatus, "loading");
    scopedPending.requests[1].resolve(membership);
    await newRequest;
    assert.equal(scopedPending.state.Teams.length, 1);
    checks++;
  }
  const join = mount();
  const pendingJoin = join.submit("handleTeamJoin");
  join.requests[0].reject(new Error("Invalid invite"));
  await pendingJoin;
  assert.equal(join.state.TeamMessage, "Invalid invite");
  assert.equal(join.state.JoinStatus, "error");
  checks++;

  const invite = mount();
  const pendingInvite = invite.submit("handleCreateInvite");
  invite.requests[0].reject(new Error("Invite unavailable"));
  await pendingInvite;
  assert.equal(invite.state.InviteMessage, "Invite unavailable");
  assert.equal(invite.state.TeamMessage, undefined, "Invite errors must not appear in the join form");
  checks++;

  const inputs = new Map();
  function inspect(node) {
    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      const attributes = node.attributes.properties;
      const value = attributes.find((attribute) => attribute.name?.getText(parsed) === "value");
      if (value?.initializer && ts.isJsxExpression(value.initializer)) {
        inputs.set(value.initializer.expression.getText(parsed), attributes);
      }
    }
    ts.forEachChild(node, inspect);
  }
  inspect(parsed);
  for (const value of ["createForm.name", "createForm.level", "createForm.season", "teamCode", "inviteTeamId"]) {
    assert.ok(inputs.get(value)?.some((attribute) => attribute.name?.getText(parsed) === "disabled"), `${value} must lock during submission`);
  }
  checks++;
  const selection = inputs.get("inviteTeamId").find((attribute) => attribute.name?.getText(parsed) === "onChange").initializer.getText(parsed);
  assert.ok(selection.includes("setInviteResult(null)"));
  assert.ok(selection.includes('setInviteMessage("")'));
  checks++;

  console.log(`Team actions: ${checks} actual-source submission checks passed`);
})().catch((error) => { console.error(error); process.exitCode = 1; });
