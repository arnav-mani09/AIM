const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const ts = require('typescript');

const root = path.resolve(__dirname, '..');
const cache = new Map();
let fetchCount = 0;
function load(relative) {
  let filename = path.resolve(root, relative);
  if (!path.extname(filename)) filename += fs.existsSync(`${filename}.ts`) ? '.ts' : '.tsx';
  if (filename.endsWith('.json')) return JSON.parse(fs.readFileSync(filename, 'utf8'));
  if (cache.has(filename)) return cache.get(filename).exports;
  const loaded = { exports: {} };
  cache.set(filename, loaded);
  const source = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    fileName: filename,
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true, resolveJsonModule: true },
  }).outputText;
  const localRequire = (specifier) => {
    if (specifier === 'next/link') return { __esModule: true, default: ({ children, ...props }) => React.createElement('a', props, children) };
    if (specifier === 'next/image') return { __esModule: true, default: (props) => React.createElement('img', { ...props, priority: undefined }) };
    if (specifier === 'next/navigation') return { usePathname: () => '/dashboard/help', useSearchParams: () => new URLSearchParams(), useRouter: () => ({ push() {} }) };
    if (specifier.startsWith('@/')) return load(specifier.slice(2));
    if (specifier.startsWith('.')) return load(path.relative(root, path.resolve(path.dirname(filename), specifier)));
    return require(specifier);
  };
  vm.runInNewContext(source, {
    module: loaded, exports: loaded.exports, require: localRequire, structuredClone, URL,
    process: { env: { NEXT_PUBLIC_BASE_URL: 'https://unreachable.invalid' } },
    fetch: () => { fetchCount += 1; throw new Error('Landing page must not contact a backend for illustrative data'); },
  }, { filename });
  return loaded.exports;
}

(async () => {
  const home = load('app/page.tsx').default;
  const markup = renderToStaticMarkup(await home());
  assert.equal(fetchCount, 0, 'landing must not wait on the film backend to render fictional examples');
  assert.match(markup, /href="\/dashboard\?tab=film(?:&amp;|#)/, 'upload CTA must navigate to film workspace');
  assert.match(markup, /href="#example"/, 'tour CTA must target a real section');
  assert.match(markup, /Illustrative sample/, 'fictional numbers must be labeled');
  assert.match(markup, /not.*accuracy|not.*validated/i, 'sample must not imply validated basketball outputs');
  assert.doesNotMatch(markup, /<button\b/, 'static landing CTAs must not be inert buttons');
  assert.doesNotMatch(markup, /Placeholder content|12 hrs|2\.1 TB|47 clips|Auto player ID|Live stats sync|Download spec sheet|Schedule walkthrough/);
  assert.match(markup, /Optional review/);
  const help = load('app/dashboard/help/page.tsx').default;
  const layout = load('app/dashboard/layout.tsx').default;
  const helpMarkup = renderToStaticMarkup(React.createElement(layout, null, React.createElement(help)));
  assert.match(helpMarkup, /href="\/dashboard\/help"/, 'help navigation must reach the in-app guide');
  assert.doesNotMatch(helpMarkup, /mailto:|support@aimsports\.com/, 'do not direct coaches to an unverified mailbox');
  assert.match(helpMarkup, /does not submit a support ticket/);
  assert.match(helpMarkup, /Never send passwords/);
  assert.match(helpMarkup, /closing or reloading the page can lose an incomplete upload session/);
  assert.equal(fetchCount, 0, 'help must remain usable when backend services are unavailable');
  console.log('Demo entry: actual landing/help render without backend fetches, with working CTA destinations and explicit sample/support limits. No browser/network.');
})().catch((error) => { console.error(error); process.exitCode = 1; });
