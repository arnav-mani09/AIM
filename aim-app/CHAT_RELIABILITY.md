# Chat reliability evidence

## Scope and implementation

Only `components/ChatPanel.tsx`, `lib/chatApi.ts`, and this new document are owned by this change. Read `AGENTS.md` and installed `node_modules/next/dist/docs/01-app/03-api-reference/01-directives/use-client.md` before editing. The client directive remains first; the callback prop remains within the existing client composition.

- A keyed inner component treats the exact token, team ID, and optional upload ID as a scope. Changing any scope value immediately renders fresh state; old history/draft/errors cannot be rendered or submitted in the new scope. Returning to an earlier scope starts fresh, not a cached conversation. Normal rerenders (including an onSeek callback change) retain current-scope history.
- An AbortController ref synchronously locks each request before any state update. The same-render double-submit cannot bypass it. Effect cleanup aborts on scope replacement/unmount. Identity and signal guards ignore late settlements even when a mock/server ignores cancellation; an old finally cannot unlock a new request.
- Failed optimistic turns roll back to the prior successful conversation. An unchanged draft restores the trimmed failed question. A draft revision counter protects subsequent typing, including an intentional clear, from recovery overwrites. No automatic retries occur. The input stays editable during requests.
- askChat keeps its existing four arguments and adds an optional fifth AbortSignal. Existing endpoint, authorization and JSON contract stay unchanged. AbortError is preserved from fetch and error/success body reads, not converted to the network fallback. The component does not announce cancellation as failure.
- Existing event marker parsing, upload-matched seek availability, and role/content-only request history remain unchanged. Extra response stats are not rendered. Added input/citation labels, busy state, status and alert roles.

## Before/after evidence

The same TypeScript-transpilation/mock-React mechanism executes the actual source, supplies controlled promises instead of askChat, and separately runs the actual API module against mocked fetch. No test framework, browser, real API, LLM, or network is used. No checked-in frontend harness existed in this checkout; a self-contained executable version is retained below rather than adding another file.

Corrected harness against HEAD: **14 of the original 16 component checks failed; 2 preservation controls passed**. Initial harness-development runs had traversal recursion, insufficient cross-realm promise flushing, and a cross-realm array assertion; those were corrected before this baseline and are not product evidence.

| Assertion | Before | After |
| --- | --- | --- |
| Same-render duplicate submission | 2 requests, expected 1 | 1 request |
| Token replacement/logout, team change, upload replacement/removal (5 cases) | Old optimistic turn visible | Fresh render; late success hidden; next payload contains only new question |
| Late error for each of those 5 transitions | OLD ERROR appeared | No old error or restored draft |
| Failure while typing | retry me overwrote new typing | new typing preserved |
| Failure after typing and clearing | retry me overwrote empty draft | Intentional empty draft preserved |
| Unchanged failure recovery/retry | Passed | Passed; failed turn not duplicated |
| Same-scope successful history/citation/hidden-stat control | Passed | Passed; 3-message next payload, matched 1:05 citation seeks to 65, absent onSeek disables it |
| Scope change/unmount cancellation and stale finally | Signal absent (expected aborted) | Old request aborted; new request remains busy/locked; unmount aborts new request |

After implementation: **23/23 component checks passed** (the original 16 plus 7 controls: explicit late-success hiding, scope round trip, success during typing, cross-upload disabled citation, accessible status/alert/input, silent AbortError recovery, empty/unauthenticated submission). API controls passed for the legacy signature, URL/auth/body, optional upload and signal forwarding, AbortError identity from fetch/error-body/success-body, ordinary network fallback, server error detail, and malformed error-body fallback.

Validation from `aim-app`:

- `./node_modules/.bin/tsc --noEmit --incremental false` — exit 0, no diagnostics.
- `./node_modules/.bin/eslint components/ChatPanel.tsx lib/chatApi.ts` — exit 0, no diagnostics.

## Limits

This is a deterministic mocked hooks/JSX harness, not React DOM or browser integration. It models keyed remounts, refs, state and effect cleanup; it does not prove concurrent rendering, Strict Mode scheduling, screen-reader announcements, focus behavior, real transport cancellation, authentication/security, server behavior, or model/statistical accuracy. Abort may not stop server computation; identity/scope isolation is the UI safety mechanism. The hidden-stat control only proves an extra mocked stats field is not rendered. Broader app/server tests and model evaluation were not run. No dependencies installed, unrelated source edits, commits, pushes or deployment.

## Reproduce locally without writing a harness file

Run from `aim-app`. The first fenced JavaScript block is executable CommonJS. The command reads it from this document and passes it to Node on stdin:

    node -e 'const fs=require("node:fs"); const text=fs.readFileSync("CHAT_RELIABILITY.md","utf8"); process.stdout.write(text.split("\u0060\u0060\u0060js\n")[1].split("\u0060\u0060\u0060")[0]);' | node

For the original-source failures, set `CHAT_BASELINE=1` on the final `node` in that pipeline. The original 16 expectations should show the failures recorded above; extra post-fix controls also run and may fail. This baseline uses frozen source from commit `ec4082e`, so it remains meaningful after this change is committed. API controls always test the working-tree API source.

```js
const fs = require('node:fs');
const vm = require('node:vm');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const root = process.cwd();
const ts = require(root + '/node_modules/typescript');
const compile = (file, imports) => { const exports={}; const source=ts.transpileModule(process.env.CHAT_BASELINE === '1' ? execFileSync('git', ['show', `ec4082e:aim-app/${file}`], {cwd:root,encoding:'utf8'}) : fs.readFileSync(`${root}/${file}`, 'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2022}}).outputText; vm.runInNewContext(source,{exports,require:(id)=>imports[id],process:{env:{}},AbortController,Error,console}); return exports; };
const deferred = ()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no});return {promise,resolve,reject};};
const makeHarness = ()=>{
 const requests=[];let instance=null;const instances=new Map();const pendingEffects=[];
 const react={useState(initial){const owner=instance,index=owner.index++;if(!(index in owner.slots))owner.slots[index]=typeof initial==='function'?initial():initial;return [owner.slots[index],value=>{owner.slots[index]=typeof value==='function'?value(owner.slots[index]):value}];},useRef(initial){const owner=instance,index=owner.index++;if(!(index in owner.slots))owner.slots[index]={current:initial};return owner.slots[index];},useEffect(effect,deps){const owner=instance,index=owner.index++;const old=owner.slots[index];if(!old||!deps||deps.some((value,offset)=>value!==old.deps[offset]))pendingEffects.push(()=>{old?.cleanup?.();owner.slots[index]={deps,cleanup:effect()};});}};
 const jsx=(type,props,key)=>({type,props:props??{},key});
 const api=compile('lib/chatApi.ts',{});
 const component=compile('components/ChatPanel.tsx',{'react':react,'react/jsx-runtime':{jsx,jsxs:jsx},'@/lib/chatApi':{...api,askChat(...args){const request={args,...deferred()};requests.push(request);return request.promise;}}}).default;
 let props={token:'token-A',teamId:1,uploadId:10,onSeek:time=>seeks.push(time)},tree;const seeks=[];
 function visit(node,path,seen){if(!node||typeof node!=='object')return node;if(Array.isArray(node))return node.map((child,index)=>visit(child,`${path}.${index}`,seen));if(typeof node.type==='function'){const identity=`${path}:${node.key??''}:${node.type.name}`;seen.add(identity);let owner=instances.get(identity);if(!owner){owner={slots:[],index:0};instances.set(identity,owner);}owner.index=0;instance=owner;return visit(node.type(node.props),`${identity}.child`,seen);}return {...node,props:{...node.props,children:visit(node.props.children,`${path}.children`,seen)}};}
 function render(change={}){props={...props,...change};const seen=new Set();tree=visit(jsx(component,props),'root',seen);for(const [identity,owner] of instances)if(!seen.has(identity)){for(const slot of owner.slots)slot?.cleanup?.();instances.delete(identity);}while(pendingEffects.length)pendingEffects.shift()();return tree;}
 function nodes(node=tree){if(!node||typeof node!=='object')return [];if(Array.isArray(node))return node.flatMap(child=>nodes(child));return [node,...nodes(node.props.children ?? null)];}
 function text(node=tree){if(node==null||typeof node==='boolean')return '';if(typeof node!=='object')return String(node);if(Array.isArray(node))return node.map(text).join(' ');return text(node.props.children ?? null);}
 const input=()=>nodes().find(node=>node.type==='input');const form=()=>nodes().find(node=>node.type==='form');
 function type(value){input().props.onChange({target:{value}});render();}
 function submit(){form().props.onSubmit({preventDefault(){}});}
 async function settle(index,value,fail=false){requests[index][fail?'reject':'resolve'](value);await new Promise(setImmediate);render();}
 function unmount(){for(const owner of instances.values())for(const slot of owner.slots)slot?.cleanup?.();instances.clear();}
 render();return {requests,render,nodes,text,input,form,type,submit,settle,unmount,seeks};
};
const cases = [
  {
    "name": "same-render submissions send once",
    "source": "async()=>{const h=makeHarness();h.type('first');h.submit();h.submit();assert.equal(h.requests.length,1);h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "token=token-B: old success hidden and new payload clean",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});assert.ok(!h.text().includes('old question'),'old optimistic turn visible');await h.settle(0,{answer:'OLD ANSWER',citations:[]});assert.ok(!h.text().includes('OLD ANSWER'));if(value!==null){h.type('new question');h.submit();assert.deepEqual(JSON.parse(JSON.stringify(h.requests[1].args[2])),[{role:'user',content:'new question'}]);}h.unmount();}",
    "field": "token",
    "value": "token-B"
  },
  {
    "name": "token=token-B: old failure hidden",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});await h.settle(0,new Error('OLD ERROR'),true);assert.ok(!h.text().includes('OLD ERROR'));assert.equal(h.input().props.value,'');h.unmount();}",
    "field": "token",
    "value": "token-B"
  },
  {
    "name": "token=null: old success hidden and new payload clean",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});assert.ok(!h.text().includes('old question'),'old optimistic turn visible');await h.settle(0,{answer:'OLD ANSWER',citations:[]});assert.ok(!h.text().includes('OLD ANSWER'));if(value!==null){h.type('new question');h.submit();assert.deepEqual(JSON.parse(JSON.stringify(h.requests[1].args[2])),[{role:'user',content:'new question'}]);}h.unmount();}",
    "field": "token",
    "value": null
  },
  {
    "name": "token=null: old failure hidden",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});await h.settle(0,new Error('OLD ERROR'),true);assert.ok(!h.text().includes('OLD ERROR'));assert.equal(h.input().props.value,'');h.unmount();}",
    "field": "token",
    "value": null
  },
  {
    "name": "teamId=2: old success hidden and new payload clean",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});assert.ok(!h.text().includes('old question'),'old optimistic turn visible');await h.settle(0,{answer:'OLD ANSWER',citations:[]});assert.ok(!h.text().includes('OLD ANSWER'));if(value!==null){h.type('new question');h.submit();assert.deepEqual(JSON.parse(JSON.stringify(h.requests[1].args[2])),[{role:'user',content:'new question'}]);}h.unmount();}",
    "field": "teamId",
    "value": 2
  },
  {
    "name": "teamId=2: old failure hidden",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});await h.settle(0,new Error('OLD ERROR'),true);assert.ok(!h.text().includes('OLD ERROR'));assert.equal(h.input().props.value,'');h.unmount();}",
    "field": "teamId",
    "value": 2
  },
  {
    "name": "uploadId=20: old success hidden and new payload clean",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});assert.ok(!h.text().includes('old question'),'old optimistic turn visible');await h.settle(0,{answer:'OLD ANSWER',citations:[]});assert.ok(!h.text().includes('OLD ANSWER'));if(value!==null){h.type('new question');h.submit();assert.deepEqual(JSON.parse(JSON.stringify(h.requests[1].args[2])),[{role:'user',content:'new question'}]);}h.unmount();}",
    "field": "uploadId",
    "value": 20
  },
  {
    "name": "uploadId=20: old failure hidden",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});await h.settle(0,new Error('OLD ERROR'),true);assert.ok(!h.text().includes('OLD ERROR'));assert.equal(h.input().props.value,'');h.unmount();}",
    "field": "uploadId",
    "value": 20
  },
  {
    "name": "uploadId=undefined: old success hidden and new payload clean",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});assert.ok(!h.text().includes('old question'),'old optimistic turn visible');await h.settle(0,{answer:'OLD ANSWER',citations:[]});assert.ok(!h.text().includes('OLD ANSWER'));if(value!==null){h.type('new question');h.submit();assert.deepEqual(JSON.parse(JSON.stringify(h.requests[1].args[2])),[{role:'user',content:'new question'}]);}h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "uploadId=undefined: old failure hidden",
    "source": "async()=>{const h=makeHarness();h.type('old question');h.submit();h.render({[field]:value});await h.settle(0,new Error('OLD ERROR'),true);assert.ok(!h.text().includes('OLD ERROR'));assert.equal(h.input().props.value,'');h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "failed request preserves newer draft",
    "source": "async()=>{const h=makeHarness();h.type('retry me');h.submit();h.render();h.type('new typing');await h.settle(0,new Error('failure'),true);assert.equal(h.input().props.value,'new typing');h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "intentional draft clearing is preserved",
    "source": "async()=>{const h=makeHarness();h.type('retry me');h.submit();h.render();h.type('new typing');h.type('');await h.settle(0,new Error('failure'),true);assert.equal(h.input().props.value,'');h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "unchanged failure restores draft and excludes failed turn on retry",
    "source": "async()=>{const h=makeHarness();h.type('retry me');h.submit();h.render();await h.settle(0,new Error('failure'),true);assert.equal(h.input().props.value,'retry me');h.submit();assert.equal(h.requests[1].args[2].length,1);h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "successful history and citations retained, stats hidden",
    "source": "async()=>{const h=makeHarness();h.type('first');h.submit();h.render();await h.settle(0,{answer:'Shot [[event:5]] unknown [[event:9]]',citations:[{event_id:5,upload_id:10,t:65}],stats:{secret:'HIDDEN_STATS'}});assert.ok(h.text().includes('1:05'));assert.ok(!h.text().includes('[[event:'));assert.ok(!h.text().includes('HIDDEN_STATS'));const citation=h.nodes().find(node=>node.type==='button'&&h.text(node)==='1:05');assert.equal(citation.props.disabled,false);citation.props.onClick();assert.equal(JSON.stringify(h.seeks),JSON.stringify([65]));h.render({onSeek:undefined});assert.equal(h.nodes().find(node=>node.type==='button'&&h.text(node)==='1:05').props.disabled,true);h.type('second');h.submit();assert.equal(h.requests[1].args[2].length,3);assert.equal(h.requests[1].args[2][1].content,'Shot [[event:5]] unknown [[event:9]]');h.unmount();}",
    "field": "uploadId"
  },
  {
    "name": "scope switch aborts old request without unlocking new request",
    "source": "async()=>{const h=makeHarness();h.type('old');h.submit();h.render({teamId:2});assert.equal(h.requests[0].args[4]?.aborted,true);h.type('new');h.submit();h.render();await h.settle(0,new Error('late failure'),true);assert.ok(h.text().includes('Thinking'));const count=h.requests.length;h.submit();assert.equal(h.requests.length,count);h.unmount();assert.equal(h.requests[1].args[4].aborted,true);}",
    "field": "uploadId"
  }
];
const extraTests = [
  {
    "name": "old success cannot appear after scope transition",
    "source": "async()=>{const h=makeHarness();h.type('old');h.submit();h.render({teamId:2});await h.settle(0,{answer:'OLD ANSWER',citations:[]});assert.ok(!h.text().includes('OLD ANSWER'));h.unmount();}"
  },
  {
    "name": "scope round trip does not resurrect conversations",
    "source": "async()=>{const h=makeHarness();h.type('old');h.submit();h.render();await h.settle(0,{answer:'answer',citations:[]});h.render({teamId:2});h.render({teamId:1});assert.ok(!h.text().includes('answer'));h.type('fresh');h.submit();assert.equal(h.requests[1].args[2].length,1);h.unmount();}"
  },
  {
    "name": "success preserves newly typed draft",
    "source": "async()=>{const h=makeHarness();h.type('question');h.submit();h.render();h.type('next draft');await h.settle(0,{answer:'answer',citations:[]});assert.equal(h.input().props.value,'next draft');h.unmount();}"
  },
  {
    "name": "cross-game citations cannot seek",
    "source": "async()=>{const h=makeHarness();h.type('question');h.submit();h.render();await h.settle(0,{answer:'[[event:5]]',citations:[{event_id:5,upload_id:99,t:65}]});assert.equal(h.nodes().find(node=>node.type==='button'&&h.text(node)==='1:05').props.disabled,true);h.unmount();}"
  },
  {
    "name": "accessible input, busy status and error alert",
    "source": "async()=>{const h=makeHarness();assert.equal(h.input().props['aria-label'],'Question for AIM');h.type('question');h.submit();h.render();assert.ok(h.nodes().some(node=>node.props.role==='status'));assert.equal(h.nodes().find(node=>node.type==='section').props['aria-busy'],true);await h.settle(0,new Error('failure'),true);assert.ok(h.nodes().some(node=>node.props.role==='alert'));h.unmount();}"
  },
  {
    "name": "AbortError is not presented as failure",
    "source": "async()=>{const h=makeHarness();h.type('question');h.submit();h.render();const error=new Error('cancelled');error.name='AbortError';await h.settle(0,error,true);assert.ok(!h.nodes().some(node=>node.props.role==='alert'));assert.equal(h.input().props.value,'question');h.unmount();}"
  },
  {
    "name": "empty and unauthenticated submissions never send",
    "source": "async()=>{const h=makeHarness();h.type('  ');h.submit();assert.equal(h.requests.length,0);h.render({token:null});h.type('question');h.submit();assert.equal(h.requests.length,0);h.unmount();}"
  }
];
const apiControls = async function(){const load=(fetch)=>{const exports={};vm.runInNewContext(ts.transpileModule(fs.readFileSync(`${root}/lib/chatApi.ts`,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,{exports,fetch,process:{env:{}},Error});return exports;};let captured;const reply={answer:'answer',citations:[]};let api=load(async(url,options)=>{captured={url,options};return {ok:true,json:async()=>reply};});const messages=[{role:'user',content:'question'}];assert.equal(await api.askChat('token',3,messages),reply);assert.equal(captured.url,'http://127.0.0.1:8000/api/v1/teams/3/chat');assert.equal(captured.options.headers.Authorization,'Bearer token');assert.equal(captured.options.body,JSON.stringify({upload_id:null,messages}));const controller=new AbortController();await api.askChat('token',3,messages,9,controller.signal);assert.equal(captured.options.signal,controller.signal);assert.equal(JSON.parse(captured.options.body).upload_id,9);const abort=new Error('cancelled');abort.name='AbortError';api=load(async()=>{throw abort;});await assert.rejects(api.askChat('token',3,messages),error=>error===abort);api=load(async()=>({ok:false,json:async()=>{throw abort;}}));await assert.rejects(api.askChat('token',3,messages),error=>error===abort);api=load(async()=>{throw new Error('offline');});await assert.rejects(api.askChat('token',3,messages),/Can't reach AIM/);api=load(async()=>({ok:false,json:async()=>({detail:'server detail'})}));await assert.rejects(api.askChat('token',3,messages),/server detail/);api=load(async()=>({ok:false,json:async()=>{throw new SyntaxError('bad json');}}));await assert.rejects(api.askChat('token',3,messages),/couldn't answer/);api=load(async()=>({ok:true,json:async()=>{throw abort;}}));await assert.rejects(api.askChat('token',3,messages),error=>error===abort);};
(async () => {
  let failures = 0;
  for (const entry of [...cases, ...extraTests]) {
    try {
      const run = vm.runInNewContext('(' + entry.source + ')', {makeHarness, assert, field:entry.field, value:entry.value, Error});
      await run();
      console.log('PASS ' + entry.name);
    } catch (error) {
      failures++;
      console.error('FAIL ' + entry.name + ': ' + error.message);
    }
  }
  await apiControls();
  console.log('PASS mocked-fetch API controls');
  console.log((cases.length + extraTests.length - failures) + '/' + (cases.length + extraTests.length) + ' component checks passed');
  process.exitCode = failures ? 1 : 0;
})().catch(error => { console.error(error); process.exitCode = 1; });
```

