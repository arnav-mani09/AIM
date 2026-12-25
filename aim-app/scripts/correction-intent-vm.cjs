const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

module.exports = function loadCorrectionIntents(values = new Map()) {
  const subject = { exports: {} };
  const source = fs.readFileSync(path.join(__dirname, "../lib/correctionIntent.ts"), "utf8");
  const sessionStorage = {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
  };
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText, {
    module: subject, exports: subject.exports, crypto: require("node:crypto").webcrypto,
    TextEncoder, Uint8Array, window: { sessionStorage },
  });
  return subject.exports;
};
