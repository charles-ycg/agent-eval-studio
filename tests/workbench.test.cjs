// Exercise the shipped script using Node's built-in test runner. No server or browser.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { createContext, runInContext } = require("node:vm");
const { setImmediate: flush } = require("node:timers/promises");

const app = ["history.js", "home.js", "app.js"].map(name =>
  readFileSync(require.resolve("../agent_eval/ui/"+name), "utf8")).join("\n");

function workbench(fetch = () => new Promise(() => {}), search = "") {
  const elements = new Map();
  function element() {
    return {
      children: [],
      style:{setProperty(){}},
      setAttribute(name,value) { this[name]=value; },
      selectedOptions: [],
      replaceChildren(...items) { this.children = items; },
      append(...items) {
        this.children.push(...items);
        for (const child of items) if (child && typeof child==="object") child.parentElement=this;
      },
      get textContent() { return this.children.map(x => x.textContent ?? x).join(" "); },
      set textContent(value) { this.children = [value]; },
      select() {},
      focus() { this.focused=true; document.activeElement=this; },
      showModal() { this.open = true; },
      escape() {
        const event = new Event("cancel", {cancelable:true});
        this.oncancel?.(event);
        if (!event.defaultPrevented) this.close();
      },
      close() { this.open = false; }
    };
  }
  const document = {
    addEventListener() {},
    querySelectorAll: () => [],
    createElement: element,
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, element());
      return elements.get(id);
    }
  };
  const location={search,href:"http://127.0.0.1/"+search};
  const history={replaceState(_,title,url){location.href=url;location.search=new URL(url).search;}};
  const view = createContext({document, clearTimeout, fetch, URLSearchParams, URL, TextDecoder, location, history});
  runInContext(app, view);
  return view;
}

test("the last response can be empty without repeating a previous turn", () => {
  const {answer} = workbench();
  const events = [{type:"answer", turn:1, data:{text:"请提供设备编号。"}}];
  for (const data of [{text:""}, {text:"  "}, {}, undefined]) {
    const card = answer("当前", {events:[...events, {type:"answer", turn:2, data}], score:0, status:"fail"});
    assert.match(card.textContent, /第 2 轮/);
    assert.match(card.textContent, /没有文本/);
    assert.doesNotMatch(card.textContent, /请提供/);
  }
});

test("an interrupted model request identifies the error separately from the last reply",()=>{
  const {answer}=workbench(undefined,"?lang=en");
  const events=[{type:"answer",turn:1,data:{text:"ready"}},
    {type:"error",turn:2,data:{type:"RuntimeError",model_error:"http_429"}}];
  const card=answer("api",{events,status:"unknown",score:null,complete:false});
  assert.match(card.textContent,/ready.*Incomplete trace · http_429/);
  assert.doesNotMatch(answer("api",{events,status:"fail",score:0}).textContent,/http_429/);
});

test("event and check values preserve JSON types and long IDs", () => {
  const {parseReport, scoreText} = workbench();
  const fields = '{"int":1,"float":1.0,"id":9007199254740993,"text":"9007199254740993"}';
  const raw = '{"events":[{"data":'+fields+'}],"checks":[{"where":'+fields+'}],"score":70.0}';
  const report = parseReport(raw);
  assert.equal(JSON.stringify(report.events[0].data), fields);
  assert.equal(JSON.stringify(report.checks[0].where), fields);
  assert.equal(scoreText(report.score), "70");
  assert.equal(scoreText(null), "—");
});

test("field paths only traverse JSON objects", () => {
  const {parseReport, fieldAt} = workbench();
  const event = parseReport('{"data":{"a":[10],"s":"123","n":1.0,"obj":{"0":false}}}');
  assert.equal(fieldAt(event, "data.obj.0"), false);
  for (const path of ["data.a.0","data.s.0","data.n.rawJSON","data.toString"]) {
    assert.equal(fieldAt(event, path), undefined);
  }
});

test("a pending preview cannot change the input under an open save dialog", async () => {
  const view = workbench();
  const field = view.document.getElementById;
  let posted;
  view.api = async (path, body) => { posted = {path, body}; };
  view.navigate = () => {};
  runInContext(`dataset='[{"id":"A"}]'; datasetName="A"; experiment={}; store()`, view);
  assert.equal(field("nameInput").value, "A");
  runInContext(`dataset='[{"id":"B"}]'; datasetName="B"; experiment={}`, view);
  await field("actionForm").onsubmit({preventDefault() {}});
  assert.equal(posted.path, "/api/datasets");
  assert.deepEqual(JSON.parse(posted.body), {name:"A", data:[{id:"A"}]});
  assert.equal(runInContext("datasetName", view), "B");
});

test("opening the editor invalidates an older pending preview", async () => {
  const view = workbench();
  let release;
  const pending = view.update(() => new Promise(resolve => { release = resolve; }));
  const field = view.document.getElementById;
  field("edit").onclick();
  field("source").value = "unsaved draft";
  release(() => field("editor").close());
  await pending;
  assert.equal(field("editor").open, true);
  assert.equal(field("source").value, "unsaved draft");
});

for (const action of ["type", "cancel", "Escape"]) {
  test(`a submitted score cannot replace the report after ${action}`, async () => {
    const view = workbench();
    const field = view.document.getElementById;
    runInContext('dataset="A"; experiment={}', view);
    const response = Promise.withResolvers();
    let submitted, applied;
    view.api = (path, body) => {
      submitted = {path, body};
      return response.promise;
    };
    view.openReport = (_, text) => { applied = text; field("editor").close(); };
    field("edit").onclick();
    field("source").value = "B";
    field("run").onclick();
    await flush();
    assert.deepEqual(submitted, {path:"/api/experiment", body:"B"});
    if (action === "type") {
      field("source").value = "C";
      field("source").oninput?.();
    } else if (action === "cancel") field("close").onclick();
    else field("editor").escape();
    response.resolve("score for B");
    await flush();
    assert.equal(applied, undefined);
    assert.equal(field("editor").open, action === "type");
    if (action === "type") {
      assert.equal(field("source").value, "C");
      view.api = async () => { throw Error("invalid C"); };
      field("run").onclick();
      await flush();
      assert.equal(field("invalid").textContent, "invalid C");
      assert.equal(field("editor").open, true);
      view.api = async () => "score for C";
      field("run").onclick();
      await flush();
      assert.equal(applied, "C");
    } else {
      field("edit").onclick();
      assert.equal(field("source").value, "A");
    }
  });
}

for (const page of ["report", "datasets", "tasks"]) {
  test(`cancelling an edit while loading ${page} leaves the page usable`, async () => {
    const rows = Promise.withResolvers();
    const view = workbench(async () => ({ok:true, json:() => rows.promise}));
    const field = view.document.getElementById;
    let previews = 0;
    field("team").click = () => { previews++; };
    if (page !== "report") view.navigate(page);
    field("edit").onclick();
    if (page === "datasets") field("close").onclick();
    else field("editor").escape();
    rows.resolve([]);
    await flush();
    assert.equal(previews, page === "report" ? 1 : 0);
    if (page === "datasets") assert.match(field("sets").textContent, /^暂无数据集 .*导入 JSON.*保存数据集.*保存全部用例/);
    if (page === "tasks") assert.match(field("history").textContent, /^暂无任务 .*选择数据集.*发起任务.*查看报告/);
  });
}
test("starting a background run keeps the preview language", async () => {
  for (const lang of ["zh","en"]) {
    const posts=[];
    const view=workbench((path,options)=>{
      if (options.method==="POST") posts.push([path,JSON.parse(options.body)]);
      return new Promise(()=>{});
    }, "?lang="+lang);
    view.startTask(7,"demo v1","demo");
    const hint=view.document.getElementById("context").textContent;
    assert.match(hint,lang==="zh" ? /已有记录.*不会运行智能体.*导入新记录/ : /saved records.*without running.*import.*new records/);
    view.document.getElementById("actionForm").onsubmit({preventDefault(){}});
    await flush();
    assert.deepEqual(posts,[["/api/tasks",{name:"demo",dataset_id:7,lang}]]);
  }
});

test("trial summaries distinguish incompatible tasks from missing attempts", () => {
  const zh=workbench(), en=workbench(undefined,"?lang=en");
  for (const [view,conflict,missing] of [[zh,/验收条件/,/次数不齐/],[en,/grading conditions/,/uneven/]]) {
    assert.match(view.trialSummary({reason:"inconsistent_trials"}),conflict);
    assert.match(view.trialSummary({reason:"unbalanced_trials"}),missing);
    assert.match(view.trialSummary({k:3,scenarios:7,any_pass:6,all_pass:2}),/6\/7.*2\/7/);
  }
});

test("CLI preview keeps a complete report read-only and preserves the original export", async () => {
  const input = '  {"rows":[]}\n';
  for (const saved of [true, false]) {
    const calls = [];
    const view = workbench((path, options) => {
      calls.push([path, options.body]);
      return {ok:true, headers:{get:k=>k==="X-Agent-Eval-View" && saved ? "report" : null},
              text:async()=>path==="/input.json" ? input : "normalized"};
    }, "?input=1&lang=en");
    const opened = [];
    view.openReport = (...args) => opened.push(args);
    await flush();
    assert.deepEqual(calls, [["/input.json",undefined], ["/api/preview?lang=en",input]]);
    assert.equal(opened.length, 1);
    const [result, editable, , options] = opened[0];
    assert.equal(result, "normalized");
    assert.equal(editable, saved ? null : input);
    assert.equal(options.original, saved ? input : undefined);
    for (const enabled of [false, true]) {
      view.inputControls(enabled);
      for (const id of ["edit","exportInput","store","storeCurrent"]) {
        const item = view.document.getElementById(id);
        assert.equal(item.hidden,!enabled);
        assert.equal(item.disabled,!enabled);
      }
    }
  }
});

test("links only open named examples or the CLI input and preserve the selected language", async () => {
  for (const [search,expected] of [
    ["?example=handoff&lang=en", ["/handoff.json?lang=en","/api/experiment?lang=en"]],
    ["?example=order", ["/order.json","/api/experiment"]],
    ["?input=1&lang=en", ["/input.json","/api/preview?lang=en"]],
    ["?input=1&example=order", ["/order.json","/api/experiment"]],
    ["?input=foo.json", ["/api/tasks"]],
    ["?example=constructor", ["/api/tasks"]],
    ["?example=/api/tasks", ["/api/tasks"]]
  ]) {
    const seen=[];
    const view=workbench(path=>{
      seen.push(path);
      if (path.startsWith("/api/")) return new Promise(()=>{});
      return {ok:true,text:async()=>"{}"};
    }, search);
    await flush();
    assert.deepEqual(seen,expected);
    const other=new URL(view.document.getElementById("language").href);
    assert.equal(other.searchParams.get("example"),new URLSearchParams(search).get("example"));
    assert.equal(other.searchParams.has("lang"),!search.includes("lang=en"));
  }
});

test("the evidence view preserves typed IDs, grouping only reported events", () => {
  const {bindings,parseReport}=workbench();
  const events=parseReport('[{"data":{"id":1,"ticket":"A"}},{"data":{"id":"1","ticket":"B"}},{"data":{"id":1,"ticket":"C"}},{"data":{"id":1,"ticket":"other"}}]');
  const rule={kind:"chain",status:"fail",key:"data.id",same_fields:["data.ticket"]};
  const rows=bindings(rule,events,[1,2,3],1,"Candidate").children;
  assert.equal(rows.length,2);
  assert.match(rows[0].textContent, /#1 "A" → #3 "C"/);
  assert.doesNotMatch(rows[0].textContent, /other/);
  assert.match(rows[1].textContent, /#2 "B"/);
});

test("an owner drilldown prioritizes critical problems within that role", () => {
  const view=workbench();
  const fail={status:"fail",owner:"Receiver"},warn={...fail,critical:true};
  const rows=[
    {id:"1",group:"G",candidate:{complete:true,status:"fail",checks:[fail]}},
    {id:"2",group:"G",candidate:{complete:true,status:"critical",
      checks:[{...warn,owner:"Dispatcher"},fail,warn]}}
  ];
  view.fixture={rows};
  runInContext("report=fixture",view);
  assert.equal(view.findSlice("groups","G").row.id,"2");
  const hit=view.findSlice("owners","Receiver");
  assert.equal(hit.row.id,"2");
  assert.equal(hit.index,2);
});

test("repeated user inputs can be labeled by scenario in the matrix",()=>{
  const {duplicateQuestions}=workbench();
  const make=text=>({candidate:{events:[{type:"user",data:{text}}]}});
  const repeated=duplicateQuestions(["return 17","return 42","return 17"].map(make));
  assert.deepEqual([...repeated],["return 17"]);
});

test("replay export retains the exact scored input, separate from full reports", () => {
  const view=workbench();
  const replay='[{"id":9007199254740993,"a":1.0}]';
  let file;
  view.download=(bytes,name)=>{file={bytes,name};};
  view.prepareDownloads("not replayable",[],false,replay);
  view.document.getElementById("exportInput").onclick();
  assert.deepEqual(file,{bytes:replay,name:"traces.json"});
});

test("counts export keeps original run order without custom fields or extra requests", () => {
  const requests=[],files=[];
  const view=workbench(path=>{requests.push(path);return new Promise(()=>{});});
  const field=view.document.getElementById;
  view.download=(text,name)=>files.push({name,text});
  const base={total:2,pass:2,fail:0,critical:0,unknown:0,regressed:0,fixed:0,baseline_pass:null,gate:true};
  const next={...base,pass:1,critical:1,regressed:1,baseline_pass:2,gate:false};
  const reports=[base,next].map(summary=>({
    summary:{...summary,custom:314159,name:"private"},rows:[{events:["private"]}],
    breakdown:{owners:["private"],usage:{input_tokens:314159}}
  }));
  const raw=JSON.stringify({variants:[{name:"private"},{prompt:"private"}],reports},null,2);
  view.prepareDownloads(raw,reports,true);
  reports[1].summary.regressed=0;
  field("exportStats").onclick();
  assert.equal(files[0].name,"aggregate.json");
  assert.deepEqual(JSON.parse(files[0].text),{schema:"agent-eval.aggregate.v1",runs:[base,next]});
  field("export").onclick();
  assert.deepEqual(files[1],{name:"experiment.json",text:raw});
  assert.deepEqual(requests,["/api/tasks"]);
  view.prepareDownloads(raw,reports,false);
  assert.equal(field("exportStats").disabled,true);
  view.prepareDownloads(raw,reports,true);
  assert.equal(field("exportStats").disabled,false);
});

test("invalid counts cannot leak custom text or trigger a full report download", () => {
  const view=workbench(undefined,"?lang=en");
  const field=view.document.getElementById;
  view.download=()=>assert.fail("unexpected download");
  const row={total:1,pass:1,fail:0,critical:0,unknown:0,regressed:0,fixed:0,baseline_pass:null,gate:true};
  for (const wrong of [{pass:"SAMPLE_SECRET"},{fixed:true},{regressed:{secret:"SAMPLE_SECRET"}},{unknown:-1},
                       {total:0},{baseline_pass:2},{gate:"true"},{gate:false},{critical:1},{fixed:0.5}]) {
    view.prepareDownloads("SAMPLE_SECRET",[{summary:{...row,...wrong}}],true);
    field("exportStats").onclick();
    assert.match(field("error").textContent,/invalid report counts/);
    assert.doesNotMatch(field("error").textContent,/SAMPLE_SECRET/);
  }
});

test("language links follow the current sample and warn on previews that cannot be restored", () => {
  const view=workbench(undefined,"?input=1&lang=en");
  const language=view.document.getElementById("language");
  view.linkLanguage("order");
  assert.equal(new URL(language.href).search,"?example=order");
  assert.equal(view.location.search,"?lang=en&example=order");
  view.linkLanguage("input");
  assert.equal(new URL(language.href).search,"?input=1");
  view.linkLanguage("");
  assert.equal(new URL(language.href).search,"");
  assert.equal(view.location.search,"?lang=en");
  view.confirm=message=>{assert.match(message,/preview/);return false;};
  assert.equal(language.onclick(),false);
});

test("leaving for Models protects local edits and imports until a restorable preview opens",async()=>{
  const trial=JSON.stringify({variants:[{name:"Sample"}],reports:[
    {summary:{gate:true},rows:[{id:"A",candidate:{status:"pass"}}]}
  ]});
  for (const lang of ["","&lang=en"]) {
    const view=workbench(async path=>({ok:true,headers:{get:()=>null},
      text:async()=>path.startsWith("/api/") ? trial : "[{}]"}),"?example=order"+lang);
    view.Option=class {};
    view.matrix=view.showPair=()=>{};
    const get=view.document.getElementById, models=get("modelsLink");
    view.confirm=message=>{assert.match(message,lang ? /current preview/ : /当前预览/);return false;};
    await flush();
    assert.notEqual(models.onclick?.(),false);
    if (lang) assert.equal(models.href,"/models?lang=en");
    get("edit").onclick();
    const draft='[{"id":"edited"}]';
    get("source").value=draft;
    get("source").oninput();
    get("run").onclick();
    await flush();
    assert.equal(get("editor").open,false);
    assert.equal(models.onclick(),false);
    assert.equal(get("language").onclick(),false);
    assert.equal(runInContext("dataset",view),draft);
    view.demo("input","CLI");
    await flush();
    assert.notEqual(models.onclick?.(),false);
    const file={name:"import.json",size:2,arrayBuffer:async()=>new TextEncoder().encode("[]").buffer};
    get("file").onchange({target:{files:[file]}});
    await flush();
    assert.equal(models.onclick(),false);
    assert.equal(runInContext("dataset",view),"[]");
    view.confirm=()=>true;
    assert.equal(models.onclick(),true);
  }
});

test("name validation focuses the field and permits 128 Unicode characters",async()=>{
  const view=workbench(undefined,"?lang=en");
  const field=view.document.getElementById, input=field("nameInput");
  const submit=()=>field("actionForm").onsubmit({preventDefault(){}});
  let name;
  view.api=async (_,body)=>{name=body.name;throw Error("server rejected");};
  view.startTask(4,"demo","demo");
  for (const invalid of ["  ","x".repeat(129)]) {
    input.value=invalid;
    await submit();
    assert.equal(name,undefined);
    assert.equal(input.focused,true);
    assert.equal(input["aria-invalid"],"true");
    assert.match(field("warning").textContent,/128 characters/);
  }
  input.value="🌱".repeat(128);
  input.oninput();
  assert.equal(input["aria-invalid"],"false");
  assert.equal(field("warning").hidden,true);
  await submit();
  assert.equal(name,input.value);
  assert.equal(input.readOnly,false);
  assert.equal(field("accept").disabled,false);
  assert.equal(field("warning").textContent,"server rejected");
});

test("missing CLI input, network failures and malformed files have distinct recovery messages",async()=>{
  const view=workbench(async()=>({ok:false,status:404}),"?input=1&lang=en");
  const field=view.document.getElementById;
  await flush();
  assert.match(field("error").textContent,/serve input.json --lang en/);
  assert.equal(field("origin").textContent,"No experiment loaded");
  view.fetch=async()=>{throw Error("offline");};
  await assert.rejects(view.api("/api/tasks"),/local workbench/);
  view.fetch=async()=>({ok:false,status:413});
  await assert.rejects(view.api("/api/tasks"),/2 MiB/);
  const file={name:"input.json",size:1,arrayBuffer:async()=>Uint8Array.of(255).buffer};
  field("file").onchange({target:{files:[file]}});
  await flush();
  assert.match(field("error").textContent,/UTF-8/);
});

test("editor links the rejected draft to its error and clears it when edited", async()=>{
  const view=workbench();
  const field=view.document.getElementById, source=field("source");
  field("edit").onclick();
  view.fetch=async()=>({ok:false,status:400,json:async()=>({error:"同一对象中出现重复字段"})});
  source.value='{"id":1,"id":2}';
  field("run").onclick();
  await flush();
  assert.equal(source.focused,true);
  assert.equal(source["aria-invalid"],"true");
  assert.match(field("invalid").textContent,/重复字段/);
  source.value='{"id":1}';
  source.oninput();
  assert.equal(source["aria-invalid"],"false");
  assert.equal(field("invalid").hidden,true);
});

test("owner drilldown locates unknown checks before any fallback on incomplete traces",()=>{
  const view=workbench();
  const pass={status:"pass",owner:"Receiver"};
  const unknown={...pass,status:"unknown"};
  const partial=(id,checks)=>({id,candidate:{complete:false,checks}});
  view.rows=[partial("A",[pass]),partial("B",[pass,unknown])];
  runInContext("report={rows}",view);
  const hit=view.findSlice("owners","Receiver");
  assert.equal(hit.row.id,"B");
  assert.equal(hit.index,1);
});

const running={id:3,name:"demo",dataset_name:"sample",revision:1,status:"running"};
const completed={...running,id:2,status:"completed"};

test("late cancellation responses cannot change page or show an unrelated error",async()=>{
  for (const failed of [false,true]) {
    const view=workbench(),get=view.document.getElementById;
    const reply=Promise.withResolvers();
    view.setTimeout=()=>{};
    view.api=async path=>path==="/api/tasks"?[running]:path==="/api/tasks/3/cancel"?reply.promise:[];
    view.navigate("tasks");
    await flush();
    const cancel=get("history").children[0].children[1].children[0];
    const pending=cancel.onclick();
    view.navigate("datasets");
    if (failed) reply.reject(Error("stale failure"));
    else reply.resolve();
    await pending;
    assert.equal(runInContext("page",view),"datasets");
    assert.equal(get("error").hidden,true);
  }
});

test("polling keeps keyboard focus on the same action even when task order changes",async()=>{
  const view=workbench(), get=view.document.getElementById;
  let poll;
  view.setTimeout=callback=>{poll=callback;};
  let tasks=[running,completed];
  view.api=async()=>tasks;
  const actions=i=>get("history").children[i].children[1].children;
  view.navigate("tasks");
  await flush();
  actions(1)[1].focus();
  tasks=[{...running,id:4},running,completed];
  poll();
  await flush();
  assert.equal(view.document.activeElement,actions(2)[1]);
  actions(1)[0].focus();
  tasks=[{...running,id:4},{...running,status:"completed"},completed];
  poll();
  await flush();
  assert.equal(view.document.activeElement,actions(1)[0]);
  assert.match(view.document.activeElement.textContent,/查看报告/);
});

test("pending comparison announces the transition and restores the previous gate on error",async()=>{
  const view=workbench(),get=view.document.getElementById;
  runInContext("report={summary:{gate:false}};referenceIndex=0;variantIndex=1;syncPair()",view);
  const reply=Promise.withResolvers();
  view.pairReport=()=>reply.promise;
  view.choosePair(1,0);
  assert.match(get("scope").textContent,/正在切换/);
  reply.reject(Error("network"));
  await flush();
  assert.match(get("scope").textContent,/当前组未通过/);
  assert.equal(get("current").selectedIndex,1);
});

test("matrix labels use overall pass counts when a filter hides cases",()=>{
  const view=workbench();
  const row={id:"A",group:"G",title:"Test",change:"same",candidate:{events:[],status:"fail",score:0}};
  const run={rows:[row]};
  const variant={name:"test",summary:{pass:1,total:2}};
  view.result={variants:[variant,variant],reports:[run,run]};
  runInContext("experiment=result;referenceIndex=0;variantIndex=1",view);
  const grid=view.caseMatrix([row],new Set());
  assert.match(grid.textContent,/全量 1\/2 通过/);
});

test("a candidate evidence link switches to trace mode and focuses the correct event",()=>{
  const view=workbench();
  const target=view.document.getElementById("candidate4");
  const summary=view.document.getElementById("event-heading");
  let aligned;
  summary.scrollIntoView=options=>{aligned=options.block;};
  target.firstElementChild=summary;
  const tracks=view.document.getElementById("trace");
  tracks.children=[null,{querySelectorAll:()=>[null,null,null,target]}];
  runInContext("active=0",view);
  const run={checks:[{status:"fail",reason:"wrong receipt",evidence:[4]}],events:[{},{},{},{name:"receipt"}]};
  const card=view.evidence("Current",run,1);
  const link=card.children[2].children[1];
  assert.match(link.textContent,/#4 receipt/);
  link.onclick();
  assert.equal(runInContext("mode",view),"trace");
  assert.equal(view.document.activeElement,summary);
  assert.equal(aligned,"center");
  assert.equal(target.open,true);
});

test("resource totals are only compared over fully covered runs", () => {
  const {resources,document}=workbench(undefined,"?lang=en");
  const box=document.getElementById("spend");
  const before={usage:{input_tokens:{n:12,total:1199},cost_usd:{n:11,total:93}}};
  const after={usage:{input_tokens:{n:12,total:3137},cost_usd:{n:11,total:41}}};
  resources(before,after,12);
  assert.match(box.textContent,/Input tokens 1,199 → 3,137/);
  assert.match(box.textContent,/Partial usage/);
  assert.match(box.textContent,/\(\+1,938\)/);
  assert.doesNotMatch(box.textContent,/Cost USD|\b93\b|\b41\b/);
  resources(after,before,12);
  assert.match(box.textContent,/\(-1,938\)/);
  resources(before,{usage:{input_tokens:{n:12,total:0}}},12);
  assert.match(box.textContent,/\(-1,199\)/);
  resources(null,{usage:{model_calls:{n:12,total:0}}},12);
  assert.match(box.textContent,/Calls 0/);
  assert.doesNotMatch(box.textContent,/→/);
  resources(null,{},12);
  assert.equal(box.hidden,true);
});

test("a matrix score inspects its own variant, including the reference",()=>{
  const view=workbench(undefined,"?lang=en");
  const row={id:"R2",group:"G",title:"Evidence",change:"same",candidate:{
    events:[{type:"user",data:{text:"Question\nDetails"}}],status:"fail",score:0}};
  const selected=[];
  view.result={variants:["A","B","C"].map(name=>({name,summary:{pass:0,total:1}})),
    reports:[1,2,3].map(()=>({rows:[row]}))};
  view.choosePair=(...selection)=>selected.push(selection);
  view.openCase=(id)=>selected.push([id]);
  runInContext("experiment=result;referenceIndex=0;variantIndex=1",view);
  const grid=view.caseMatrix([row],new Set());
  assert.match(grid.textContent,/Evidence/);
  const cells=grid.children[0].children[1].children[0].children;
  for (const cell of cells.slice(1,4)) cell.children[0].onclick();
  assert.deepEqual(selected,[[1,0,"R2"],["R2"],[0,2,"R2"]]);
});

test("prioritize changed outcomes without hiding critical cases",()=>{
  const {priority}=workbench();
  const make=(status,change)=>({change,candidate:{status}});
  const list=[make("fail","same"),make("pass","fixed"),make("fail","regressed"),make("critical","regressed")];
  assert.deepEqual(list.sort((a,b)=>priority(a)-priority(b)).map(priority),[0,1,2,4]);
});

test("only a passed current case with a failed optional handoff check needs review",()=>{
  const {failedHandoffIndex}=workbench();
  const check={status:"fail",where:{type:"handoff"},required:false};
  const baseline={status:"pass",checks:[check]};
  const find=(status,rule)=>failedHandoffIndex({baseline,candidate:{status,score:50,checks:[rule]}});
  assert.equal(find("pass",check),0);
  for (const status of ["fail","critical","unknown"]) assert.equal(find(status,check),-1);
  for (const change of [{status:"pass"},{status:"unknown"},{required:true},{required:undefined},
    {critical:true},{where:{type:"tool"}},{where:undefined}]) {
    assert.equal(find("pass",{...check,...change}),-1);
  }
});

test("handoff review filters cases, opens the failed check and follows the current variant",()=>{
  const rule={status:"fail",required:false,weight:1,label:"Formatting",reason:"format",evidence:[]};
  const handoff={...rule,label:"Source pages",where:{type:"handoff"},reason:"Check the page numbers"};
  const row=(id,status,checks)=>({id,title:id,group:"Review",candidate:{events:[],score:50,status,checks}});
  const normal=row("clean","pass",[rule]), failed=row("failed","fail",[{...rule,required:true}]);
  const review=row("check","pass",[rule,handoff,handoff]);
  const summary={baseline_pass:null,total:3,pass:2,fail:1,unknown:0,critical:0,gate:false};
  const reports=[{rows:[normal,failed],summary:{...summary,total:2,pass:1}},{rows:[review,normal,failed],summary}];
  for (const lang of ["","?lang=en"]) {
    const view=workbench(undefined,lang), get=view.document.getElementById;
    view.Option=class { constructor(text,value){this.text=text;this.value=value;} };
    view.renderReplay=()=>"";
    view.reports=reports;
    runInContext("experiment={reports,variants:[{name:'A'},{name:'B'}]}",view);
    get("search").value=get("group").value="";
    get("summary").querySelectorAll=get("variants").querySelectorAll=()=>[];
    get("work").classList={toggle(){}};
    const picker=get("picker"),filter=get("filter");
    picker.add=picker.append;
    picker.selectedIndex=0;
    Object.defineProperty(picker,"options",{get(){return this.children;}});
    filter.replaceChildren=function(...options){this.children=options;this.value=options[0].value;};
    const option=()=>filter.children[1].children.find(x=>x.value==="handoff");
    view.showPair(-1,1,reports[1]);
    assert.equal(option().text,lang?"Passed, check handoff":"已通过，交接待核对");
    assert.equal(runInContext("active",view),0);
    filter.value=option().value;
    filter.onchange();
    assert.equal(get("count").textContent,"1/3");
    assert.equal(picker.children[0].value,"check");
    assert.equal(runInContext("active",view),1);
    assert.match(get("detail").textContent,/Source pages.*Check the page numbers/);
    view.showPair(-1,0,reports[0]);
    assert.equal(option(),undefined);
    assert.equal(filter.value,"all");
    assert.equal(get("count").textContent,"2/2");
  }
});

function historyView() {
  const view=workbench(undefined,"?lang=en");
  const get=view.document.getElementById;
  view.Option=class {
    constructor(text,value){this.text=text;this.value=String(value);}
  };
  for (const id of ["baseVariant","newVariant"]) {
    const control=get(id);
    Object.defineProperty(control,"value",{get(){return this.children[this.selectedIndex]?.value;}});
  }
  runInContext('page="tasks"',view);
  return [view,get];
}

const variants=[{name:"base",summary:{pass:2,total:4}},{name:"client-v2",summary:{pass:3,total:4}}];

test("pair only completed runs, keeping each variant and the returned report intact",async()=>{
  const [view,get]=historyView(), calls=[];
  view.setTimeout=()=>{};
  view.api=async(path,data,raw)=>{
    calls.push([path,data,raw]);
    return raw ? "original" : variants;
  };
  view.showTasks([running,completed]);
  assert.equal(get("compareRuns").hidden,true);
  view.showTasks([running,completed,{...completed,id:1,dataset_name:"Corpus",revision:3}]);
  assert.equal(get("compareRuns").hidden,false);
  get("compareRuns").onclick();
  await flush();
  assert.deepEqual(calls.map(c=>c[0]),["/api/tasks/1/variants?lang=en","/api/tasks/2/variants?lang=en"]);
  assert.equal(get("baseRevision").textContent,"Corpus · v3");
  assert.equal(get("newVariant").title,"client-v2");
  assert.equal(get("runCompare").disabled,false);
  assert.equal(get("newVariant").value,"client-v2");
  get("baseVariant").selectedIndex=0;
  let opened;
  view.openReport=(raw,input,title,opts)=>{opened=[raw,input,title,opts.original];};
  await get("pairForm").onsubmit(new Event("submit"));
  assert.deepEqual(JSON.parse(JSON.stringify(calls[2])),["/api/compare-tasks?lang=en",
    {baseline:{task_id:1,variant:"base"},candidate:{task_id:2,variant:"client-v2"}},true]);
  assert.deepEqual(opened,["original",null,"#1 → #2","original"]);
  assert.equal(get("runPair").open,false);
});

test("a late variant list or comparison never replaces a newer selection",async()=>{
  const [view,get]=historyView();
  const loading=Promise.withResolvers(), pending=Promise.withResolvers();
  view.api=async path=>path.includes("/1/") ? loading.promise : path.startsWith("/api/compare-") ? pending.promise : variants;
  view.compareRuns([{...completed,id:2},{...completed,id:1},{...completed,id:3}]);
  await flush();
  assert.equal(get("runCompare").disabled,true);
  get("baseTask").value="2";
  await get("baseTask").onchange();
  assert.equal(get("runCompare").disabled,true);
  assert.match(get("pairWarning").textContent,/two different/);
  get("baseTask").value="3";
  await get("baseTask").onchange();
  loading.reject(Error("stale"));
  await flush();
  assert.equal(get("baseVariant").value,"client-v2");
  assert.equal(get("pairWarning").hidden,true);
  assert.equal(get("runCompare").disabled,false);
  let opened=false;
  view.openReport=()=>{opened=true;};
  const action=get("pairForm").onsubmit(new Event("submit"));
  assert.equal(get("newTask").disabled,true);
  get("cancelPair").onclick();
  pending.resolve("previous");
  await action;
  assert.equal(opened,false);
});

test("a legacy run or unmatched inputs leave the selector open for a different pair",async()=>{
  const [view,get]=historyView();
  view.api=async path=>{
    if (path.includes("/1/")) throw Error("legacy");
    if (path.startsWith("/api/compare-")) throw Error("Check case IDs");
    return variants;
  };
  view.compareRuns([{...completed,id:2},{...completed,id:1},{...completed,id:3}]);
  await flush();
  assert.equal(get("runCompare").disabled,true);
  assert.match(get("pairWarning").textContent,/#1 · legacy/);
  get("newTask").value="3";
  await get("newTask").onchange();
  assert.equal(get("runCompare").disabled,true);
  assert.equal(get("pairWarning").hidden,false);
  assert.match(get("pairWarning").textContent,/#1 · legacy/);
  get("baseTask").value="2";
  await get("baseTask").onchange();
  await get("pairForm").onsubmit(new Event("submit"));
  assert.equal(get("runCompare").disabled,false);
  assert.equal(get("newTask").disabled,false);
  assert.equal(get("runPair").open,true);
  assert.match(get("pairWarning").textContent,/Check case IDs/);
  get("newVariant").onchange();
  assert.equal(get("pairWarning").hidden,true);
});

test("matrix navigation keeps its case when a different title matches the query",async()=>{
  const view=workbench(),get=view.document.getElementById;
  const rows=[
    {id:"R1",title:"Earlier title",candidate:{events:[]}},
    {id:"R2",title:"Renamed second case",candidate:{events:[]}}
  ];
  view.pairReport=async()=>({rows});
  let displayed;
  view.showPair=(_,__,run)=>{
    const match=run.rows.find(r=>r.id===runInContext("selected",view) &&
      view.matchesSearch(r,get("search").value.trim().toLowerCase()));
    displayed=match?.id;
  };
  view.revealCase=()=>{};
  for (const query of ["renamed","renamed first","R1"]) {
    get("search").value=query;
    view.choosePair(1,0,"R1");
    await flush();
    assert.equal(displayed,"R1");
    assert.equal(get("search").value,query==="R1"?"R1":"");
  }
});

test("returning to a run ignores the first request even when the ID matches",async()=>{
  const [view,get]=historyView();
  const first=Promise.withResolvers();
  let count=0;
  view.api=async path=>path.includes("/1/") && !count++ ? first.promise : variants;
  view.compareRuns([{...completed,id:2},{...completed,id:1},{...completed,id:3}]);
  await flush();
  for (const id of ["3","1"]) {
    get("baseTask").value=id;
    await get("baseTask").onchange();
  }
  first.reject(Error("old request"));
  await flush();
  assert.equal(get("baseVariant").value,"client-v2");
  assert.equal(get("pairWarning").hidden,true);
  assert.equal(get("runCompare").disabled,false);
});
