const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const handlers = new Map();
function visit(node) {
  if (ts.isVariableDeclaration(node) && ["handleCreateTeam", "handleTeamJoin", "handleCreateInvite"].includes(node.name.getText(parsed))) {
    handlers.set(node.name.getText(parsed), node.initializer.getText(parsed));
  }
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.equal(handlers.size, 3);
const output = ts.transpileModule(`globalThis.handlers = {${[...handlers].map(([name, callback]) => `${name}: ${callback}`).join(",")}}`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount() {
  const state = { Teams: [], TeamsRefreshRevision: 0, CreateForm: { name: "New team", level: "Varsity", season: "2026" } };
  const requests = [];
  const context = {
    Error, Number, authToken: "synthetic-token", teamCode: "CODE", inviteTeamId: 7,
    createForm: state.CreateForm,
    teamActionsActive: { current: true }, createTeamPending: { current: false },
    joinTeamPending: { current: false }, invitePending: { current: false },
    router: { push() { throw new Error("Unexpected redirect"); } },
    FormData: class { get(name) { return name === "expires" ? "24" : "2"; } },
  };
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
  const event = () => ({ preventDefault() {}, currentTarget: {} });
  return { state, context, requests, submit: (name) => context.handlers[name](event()) };
}

(async () => {
  let checks = 0;
  const actions = [
    ["handleCreateTeam", "createTeam", { id: 8, team: { name: "New team" } }],
    ["handleTeamJoin", "joinTeam", { id: 8, role: "member", team: { name: "Joined team" } }],
    ["handleCreateInvite", "createInvite", { code: "NEW_CODE", role: "member" }],
  ];
  for (const [handler, requestName, result] of actions) {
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
