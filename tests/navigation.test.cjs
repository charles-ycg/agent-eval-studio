// Boot the deferred scripts together. Keep the router, sidebar and form handlers intact.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {createContext, runInContext} = require("node:vm");
const {setImmediate: flush} = require("node:timers/promises");
const read = file => readFileSync(require.resolve("../agent_eval/ui/"+file), "utf8");
const summary = {total:3, pass:1, fail:1, critical:0, unknown:1, baseline_pass:null, regressed:0, fixed:0, gate:false};
const cases = ["passed","failed","missing"].map((id,i)=>({
  id, title:id, group:"demo", complete:i!==2,
  events:i===2?[]:[{type:"answer",name:"reply",agent:"a",turn:1,
    data:{value:i===1?JSON.rawJSON("9007199254740993"):1,weight:JSON.rawJSON("1.00")}}],
  checks:[{id:"answer",label:"value",kind:"equals",where:{type:"answer"},path:"data.value",value:1}]
}));
const input=JSON.stringify({variants:[{name:"parallel",cases}]});
const rows = cases.map(({events,checks,...row},i)=>{
  const status=["pass","fail","unknown"][i];
  return {...row,candidate:{events,status,checks:[{...checks[0],status}]}};
});
const experiment = {variants:[{name:"parallel", summary}], reports:[{rows, summary}]};

function element(tag) {
  return {
    tag, children:[], selectedOptions:[], classList:{toggle(){}},
    contains(other){ return this===other || descendants(this).includes(other); },
    setAttribute(key,value){ this[key]=value; }, removeAttribute(key){ delete this[key]; },
    append(...items){ this.children.push(...items); }, add(option){ this.append(option); },
    replaceChildren(...items){ this.children=items; if (items[0] instanceof Option) this.value=items[0].value; },
    get firstChild(){ return this.children[0]; },
    get textContent(){ return this.children.map(x=>x.textContent??x).join(""); },
    set textContent(value){ this.replaceChildren(value); },
    focus(){ this.focused=true; },
    click(){ if (!this.disabled) this.onclick({preventDefault(){}}); },
    showModal(){ this.open=true; }, close(){ this.open=false; }, select(){}, querySelectorAll(){ return []; }
  };
}
class Option { constructor(text,value){ this.text=text; this.value=value; } }
function descendants(node) {
  return node.children.filter(child=>child?.tag).flatMap(child=>[child,...descendants(child)]);
}

async function boot(search="?view=overview&example=handoff") {
  const location=new URL(search,"http://localhost/");
  const models=location.pathname==="/models";
  const html=read(models?"models.html":"index.html");
  const nodes = new Map([...html.matchAll(/<(\w+)[^>]*\bid="([^"]+)"/g)].map(([,tag,id])=>[id,Object.assign(element(tag),{id})]));
  const get = id=>nodes.get(id);
  const nav=element("nav"), main=element("main"), bar=element("div"), ready=[], saves=[], keydowns=[];
  nav.querySelector=selector=>descendants(nav).find(x=>selector==="a"?x.tag==="a":x["aria-current"]);
  get("shade").hidden=true;
  const buttons = key=>[...html.matchAll(new RegExp(`data-${key}="([^"]+)"`,"g"))]
    .map(([,value])=>Object.assign(element("button"),{dataset:{[key]:value}}));
  const tabs=buttons("library"), modes=buttons("mode");
  const document={
    getElementById:get, createElement:element, createElementNS:(_,tag)=>element(tag),
    addEventListener(event,handler){
      if (event==="DOMContentLoaded") ready.push(handler);
      if (event==="keydown") keydowns.push(handler);
    },
    querySelector: selector=>({"#sidebar nav":nav,".bar":bar,main})[selector]||
      modes.find(x=>selector===`[data-mode="${x.dataset.mode}"]`),
    querySelectorAll: selector=>({"[data-library]":tabs,"[data-mode]":modes,
      "main > section":["overview","evaluations","report","datasets","tasks","annotation","prompts","playground","settings"].map(get)})[selector]||[]
  };
  const history={replaceState(_,title,href){ location.href=href; }};
  let finishPublic;
  async function fetch(path,{body}) {
    if (path==="/api/tasks") return Response.json([]);
    if (["/tools.json","/single.json","/team.json","/retry.json","/handoff.json","/handoff.json?lang=en"].includes(path)) return new Response(input);
    if (["/api/experiment","/api/experiment?lang=en","/api/preview"].includes(path) && body===input) return Response.json(experiment);
    if (path==="/api/datasets") { if (body) saves.push(body); return Response.json([]); }
    if (path==="/api/model/catalog") return new Promise(resolve=>{finishPublic=()=>resolve(Response.json([]));});
    if (path==="/api/library/regression") return Response.json({items:[{id:"calc",prompt:"1+1",metric:"exact",answer:"2"}]});
    throw Error(path);
  }
  const view=createContext({document,location,history,fetch,Option,URL,URLSearchParams,TextDecoder,clearTimeout,
    scrollTo(){}, removeEventListener(){}, matchMedia:()=>({matches:true,addEventListener(){}})});
  view.window=view;
  const keydown=key=>keydowns.forEach(handler=>handler({key}));
  if (models) {
    runInContext(read("shell.js"),view);
    return {nav,get,location,keydown};
  }
  for (const [,file] of html.matchAll(/<script[^>]*src="\/([^"]+)"[^>]*>/g)) runInContext(read(file),view,{filename:file});
  view.detail=row=>{ get("detail").textContent=row.id; }; // Replay has separate rendering tests.
  get("detail").querySelector=()=>get("detail");
  get("work").scrollIntoView=()=>{};
  ready.forEach(handler=>handler());
  await flush();
  assert.equal(get("error").hidden,true,get("error").textContent);
  const link=key=>descendants(nav).find(x=>x.href && new URL(x.href,location).searchParams.get("view")===key);
  return {nav,get,link,location,bar,main,saves,keydown,tab:key=>tabs.find(x=>x.dataset.library===key),modes,finish:()=>finishPublic()};
}

test("six main destinations stay visible and More tools retains the bilingual links",async()=>{
  for (const lang of ["","en"]) {
    const {nav,get,link,location}=await boot("?view=evaluations&lang="+lang);
    const more=nav.children.find(x=>x.tag==="details");
    assert.ok(more && !more.open);
    assert.equal(more.firstChild.tag,"summary");
    assert.equal(more.firstChild.textContent,lang?"More tools":"更多工具");
    assert.deepEqual(nav.children.filter(x=>x.tag==="a").map(x=>new URL(x.href).searchParams.get("view")),
      ["report","traces","overview","evaluations","datasets","tasks"]);
    const tools=more.children.filter(x=>x.tag==="a");
    assert.deepEqual(tools,[get("modelsLink"),...["annotation","prompts","playground","settings"].map(link)]);
    for (const item of tools) assert.equal(new URL(item.href,location).searchParams.get("lang")||"",lang);
  }
});

test("a deep link reveals its tool and reopening the drawer focuses it after a manual collapse",async()=>{
  for (const [path,title] of [["?view=annotation&example=handoff","人工标注"],
    ["?view=annotation&example=handoff&lang=en","Annotation"],["/models","基模评测"],["/models?lang=en","Models"]]) {
    const {nav,get,location,keydown}=await boot(path);
    const more=nav.children.find(x=>x.tag==="details");
    const current=nav.querySelector("[aria-current]");
    assert.equal(more.open,true);
    assert.equal(current.textContent,title);
    assert.ok(more.contains(current));
    more.open=false;
    get("menu").click();
    assert.equal(more.open,true);
    assert.equal(current.focused,true);
    keydown("Escape");
    assert.equal(get("menu")["aria-expanded"],"false");
    assert.equal(get("shade").hidden,true);
    assert.equal(get("menu").focused,true);
    const expected=new URL(path,"http://localhost/");
    assert.equal(location.pathname,expected.pathname);
    assert.deepEqual(Object.fromEntries(location.searchParams),Object.fromEntries(expected.searchParams));
  }
});

test("overview survives initial scoring and sidebar links switch between traces and experiments",async()=>{
  const {get,link,location,modes}=await boot();
  assert.equal(get("overview").hidden,false);
  assert.match(get("overview").textContent,/parallel/);
  assert.equal(link("overview")["aria-current"],"page");
  for (const [target,mode] of [["traces","trace"],["report","inspect"]]) {
    link(target).click();
    assert.equal(link(target)["aria-current"],"page");
    assert.equal(get("report").hidden,false);
    assert.equal(get("list").hidden,mode==="trace");
    assert.equal(modes.find(x=>x["aria-pressed"]==="true").dataset.mode,mode);
    assert.equal(location.searchParams.get("view")||"report",target);
    assert.equal(location.searchParams.get("example"),"handoff");
  }
});

test("opening the sidebar isolates background controls until a destination is chosen",async()=>{
  const {get,link,bar,main}=await boot();
  get("menu").click();
  assert.equal(link("overview").focused,true);
  for (const el of [bar,main]) assert.equal(el.inert,true);
  link("report").click();
  for (const el of [bar,main]) assert.equal(el.inert,false);
  assert.equal(get("menu").focused,true);
  assert.equal(get("shade").hidden,true);
});

test("canceling input edits keeps the active trace and its deep link",async()=>{
  const {get,link,location}=await boot("?view=traces&example=handoff");
  get("edit").click();
  assert.equal(get("editor").open,true);
  get("close").click();
  assert.equal(get("editor").open,false);
  assert.equal(location.searchParams.get("view"),"traces");
  assert.equal(link("traces")["aria-current"],"page");
  assert.equal(get("list").hidden,true);
});

function evaluationButton(get,label) {
  return descendants(get("evaluations")).find(x=>x.tag==="button" && x.textContent===label);
}

test("the evaluation center offers four paths and opens Models in the current language",async()=>{
  for (const [lang,headings,label] of [
    ["",["基模评测","单智能体评测","多智能体评测","生产评测"],"打开基模评测"],
    ["en",["Model evaluation","Agent evaluation","Multi-agent evaluation","Production evaluation"],"Open Models"]
  ]) {
    const {get,location}=await boot("?view=evaluations&lang="+lang);
    const cards=descendants(get("evaluations")).filter(x=>x.className?.split(" ").includes("choice"));
    assert.deepEqual(cards.map(x=>x.firstChild.textContent),headings);
    let target;
    get("modelsLink").onclick=()=>{ target=new URL(get("modelsLink").href,location); };
    evaluationButton(get,label).click();
    assert.equal(target.pathname,"/models");
    assert.equal(target.searchParams.get("lang")||"",lang);
  }
});

test("each example opens a report directly from an empty evaluation center",async()=>{
  for (const [label,example] of [["回放工具调用","tools"],["查看单个 Agent 的回答","single"],["对比团队","team"],
    ["查看模拟示例","handoff"],["模拟预约重试","retry"]]) {
    const {get,location}=await boot("?view=evaluations");
    assert.equal(get("report").hidden,true);
    evaluationButton(get,label).click();
    await flush();
    assert.equal(get("report").hidden,false,get("error").textContent);
    assert.equal(location.searchParams.get("example"),example);
    assert.equal(get("count").textContent,"3/3");
  }
});

test("a sample selected on first visit survives a language switch, replacement and reload",async()=>{
  const {get}=await boot("?view=evaluations");
  evaluationButton(get,"查看模拟示例").click();
  await flush();
  const en=await boot(new URL(get("language").href).search);
  assert.match(en.get("origin").textContent,/Parallel pickups/);
  en.link("evaluations").click();
  evaluationButton(en.get,"Qwen3 answers").click();
  await flush();
  assert.equal(en.get("error").hidden,true,en.get("error").textContent);
  assert.equal(en.location.searchParams.get("example"),"single");
  const refreshed=await boot(en.location.search);
  assert.match(refreshed.get("origin").textContent,/Single agent/);
  assert.equal(refreshed.get("report").hidden,false);
  assert.equal(new URL(refreshed.get("language").href).searchParams.get("example"),"single");
});

test("importing a redacted trace opens its report and links current checks to failure evidence",async()=>{
  const {get,link}=await boot("?view=evaluations");
  let opened=0;
  const file=get("file");
  file.onclick=()=>opened++;
  evaluationButton(get,"导入已脱敏的记录").click();
  assert.equal(opened,1);
  file.files=[new File([input],"redacted.json")];
  file.onchange({target:file});
  await flush();
  assert.equal(get("report").hidden,false,get("error").textContent);
  assert.ok(get("origin").textContent.includes("redacted.json"));
  link("evaluations").click();
  const check=descendants(get("evaluations")).find(x=>x.tag==="button" && x.textContent.startsWith("equals"));
  assert.match(check.textContent,/失败 1/);
  check.click();
  assert.equal(get("report").hidden,false);
  assert.equal(get("detail").textContent,"failed");
  assert.equal(get("detail").focused,true);
});

test("a late public catalog cannot replace the selected regression library",async()=>{
  const {get,link,tab,location,finish}=await boot("?view=overview");
  assert.match(get("overview").textContent,/parallel/);
  link("datasets").click();
  tab("public").click();
  tab("regression").click();
  await flush();
  assert.match(get("catalogBody").textContent,/calc/);
  finish();
  await flush();
  assert.match(get("catalogBody").textContent,/calc/);
  assert.equal(tab("regression")["aria-pressed"],"true");
  assert.equal(location.searchParams.get("library"),"regression");
});

test("saving failed cases sends only checked IDs and keeps the original numeric literals",async()=>{
  const {get,tab,saves,location}=await boot();
  descendants(get("overview")).find(x=>x.textContent==="查看未通过的用例").click();
  assert.equal(tab("bad")["aria-pressed"],"true");
  const fields=descendants(get("badCases"));
  const boxes=fields.filter(x=>x.type==="checkbox");
  assert.deepEqual(boxes.map(x=>x["aria-label"]).sort(),["failed","missing"]);
  const save=fields.find(x=>x.tag==="button" && x.textContent.includes("保存为数据集"));
  assert.ok(boxes.every(box=>box.checked));
  fields.find(x=>x.textContent==="取消全选").click();
  assert.ok(boxes.every(box=>!box.checked));
  assert.equal(save.disabled,true);
  const selected=boxes.find(x=>x["aria-label"]==="failed");
  selected.checked=true;
  selected.onchange();
  save.click();
  assert.equal(get("action").open,true);
  assert.match(get("context").textContent,/勾选.*各组.*新增版本/);
  get("nameInput").value="retry";
  await get("actionForm").onsubmit({preventDefault(){}});
  assert.equal(get("action").open,false);
  assert.equal(saves.length,1);
  assert.deepEqual(JSON.parse(saves[0]).case_ids,["failed"]);
  assert.ok(saves[0].includes(input));
  assert.equal(tab("custom")["aria-pressed"],"true");
  assert.equal(location.searchParams.has("library"),false);
});
