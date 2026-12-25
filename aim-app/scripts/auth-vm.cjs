const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

module.exports = function loadAuth(globals) {
  const cache = new Map();
  function load(filename) {
    if (cache.has(filename)) return cache.get(filename);
    const subject = { exports: {} };
    const output = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
      compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
    }).outputText;
    vm.runInNewContext(output, {
      ...globals, Error, DOMException, AbortController, module: subject, exports: subject.exports,
      require(specifier) {
        if (!specifier.startsWith(".")) throw new Error(`Unexpected import ${specifier}`);
        return load(path.resolve(path.dirname(filename), `${specifier}.ts`));
      },
    }, { filename });
    cache.set(filename, subject.exports);
    return subject.exports;
  }
  return load(path.resolve(__dirname, "../lib/authRequest.ts"));
};
