const {test}=require("node:test");
const assert=require("node:assert/strict");
const {createContext,runInContext}=require("node:vm");
const {readFileSync}=require("node:fs");
const {setImmediate:flush}=require("node:timers/promises");
const script=readFileSync(require.resolve("../agent_eval/ui/lab.js"),"utf8");
const enabled={enabled:true,model:"sample",protocol:"openai",host:"localhost:8080"};
const response=(data,status=200,session="test-session")=>({
  status,ok:status===200,json:async()=>data,headers:{get:key=>key==="X-Playground-Session"?session:null}
});
const reply=text=>response({text,usage:{model_calls:1,duration_ms:80,input_tokens:0}});

function lab({english=true,fetch=()=>response({enabled:false}),saved=null}={}) {
  const requests=[],copies=[],confirmations=[],guards=[];
  function node(tag,cls,...children) {
    return {tag,className:cls,children,validity:{badInput:false},value:"",disabled:false,
      append(...items){this.children.push(...items);},
      replaceChildren(...items){this.children=items;},
      setAttribute(key,value){this[key]=value;},
      get textContent(){return this.children.map(c=>c.textContent??c).join(" ");},
      set textContent(value){this.children=[value];},
      set innerHTML(value){assert.fail("Unsafe HTML");},
      focus(){this.focused=true;},click(){if(!this.disabled)return this.onclick();}};
  }
  const roots={prompts:node("section"),playground:node("section"),settings:node("section"),language:{click(){this.clicked=true;}}};
  let page;
  const storage={data:saved,writes:0,
    getItem(){return this.data;},setItem(key,data){this.writes++;this.data=data;},removeItem(){this.writes++;this.data=null;}};
  const view=createContext({
    window:{addEventListener(type,fn){if(type==="beforeunload")guards.push(fn);}},
    english,t:(zh,en)=>english?en:zh,AbortController,localStorage:storage,
    node,$:id=>roots[id],Option:class {constructor(text,value){this.textContent=text;this.value=value;}},
    button:(label,onclick,cls)=>Object.assign(node("button",cls,label),{onclick}),
    actions:(...items)=>node("div","tools",...items),
    navigator:{clipboard:{writeText:text=>copies.push(text)}},
    confirm:text=>{confirmations.push(text);return view.allow;},allow:true,
    fetch:(path,options)=>{requests.push({path,...options});return fetch(options);},
    navigate(name,seed){page=roots[name];view.window.StudioLab.open(name,seed);}
  });
  runInContext(script,view);
  const all=el=>[el,...(el.children??[]).filter(c=>typeof c==="object").flatMap(all)];
  function find(key) {
    const el=all(page).find(x=>x.id===key || x.tag==="button" && x.textContent===key);
    assert.ok(el,key);
    return el;
  }
  function edit(key,text) {
    const el=find(key);
    el.value=text;
    el.oninput?.();
    el.onchange?.();
  }
  return {view,roots,storage,requests,copies,confirmations,open:view.navigate,find,edit,
    warnsBeforeLeave(){
      const event={preventDefault(){this.blocked=true;}};
      guards.forEach(fn=>fn(event));
      return !!event.blocked;
    },
    click:key=>find(key).click(),text:()=>page.textContent,controls:()=>all(page).map(el=>el.tag)};
}

test("only an explicit save persists versions, and restore until saved is a draft",()=>{
  const {open,storage,click,edit,find,requests,view}=lab();
  open("prompts","first");
  edit("lib-name","Routing");
  edit("lib-system","<b>system</b>");
  assert.equal(storage.writes,0);
  click("Save version");
  click("Save version");
  assert.equal(storage.writes,1);
  edit("lib-prompt","second");
  click("Save version");
  edit("lib-version","0");
  click("Restore draft");
  assert.equal(find("lib-prompt").value,"first");
  assert.equal(storage.writes,2);
  click("Save version");
  assert.deepEqual(JSON.parse(storage.data)[0].versions.map(v=>v.prompt),["first","second","first"]);
  const reopened=lab({saved:storage.data});
  reopened.open("prompts");
  reopened.click("Routing v3");
  assert.equal(reopened.find("lib-system").value,"<b>system</b>");
  view.allow=false;
  click("Delete");
  assert.ok(storage.data);
  view.allow=true;
  click("Delete");
  assert.equal(storage.data,null);
  assert.equal(find("lib-prompt").value,"");
  assert.deepEqual(requests,[]);
});

test("leaving a page warns for an unsaved prompt or a pending request only",async()=>{
  const delayed=Promise.withResolvers();
  const ui=lab({fetch:o=>o.method?delayed.promise:response(enabled)});
  ui.open("prompts","a prompt");
  ui.edit("lib-name","Test");
  assert.equal(ui.warnsBeforeLeave(),true);
  ui.click("Save version");
  assert.equal(ui.warnsBeforeLeave(),false);
  ui.click("Open in Playground");
  await flush();
  const sent=ui.click("lab-send");
  ui.open("settings");
  assert.equal(ui.warnsBeforeLeave(),true);
  delayed.resolve(reply("done"));
  await sent;
  assert.equal(ui.warnsBeforeLeave(),false);
});

test("corrupt or changed storage and write failures leave existing data and draft untouched",()=>{
  for (const saved of ["{",'[{"name":"x","versions":[null]}]']) {
    const ui=lab({saved});
    ui.open("prompts","text");
    assert.equal(ui.find("Save version").disabled,true);
    assert.equal(ui.storage.data,saved);
    assert.match(ui.text(),/Saving is disabled/);
  }
  const ui=lab();
  ui.open("prompts","draft");
  ui.edit("lib-name","name");
  ui.storage.data="[]";
  ui.click("Save version");
  assert.match(ui.text(),/changed elsewhere/);
  ui.storage.data=null;
  ui.storage.setItem=()=>{throw Error("private");};
  ui.click("Save version");
  assert.match(ui.text(),/Write failed/);
  assert.doesNotMatch(ui.text(),/private/);
  assert.equal(ui.find("lib-prompt").value,"draft");
});

test("offline copies are local, imports replace old system instructions, and drafts are never sent",async()=>{
  const ui=lab({english:false});
  ui.open("prompts","问题");
  ui.edit("lib-system","只回复 A");
  ui.edit("lib-name","临时草稿");
  ui.click("进入在线调试");
  await flush();
  assert.match(ui.text(),/离线预览/);
  assert.equal(ui.find("lab-send").disabled,true);
  await ui.click("复制 JSON");
  assert.deepEqual(JSON.parse(ui.copies[0]),{prompt:"问题",system:"只回复 A",max_tokens:256});
  ui.click("转到提示词库");
  assert.equal(ui.find("lib-name").value,"临时草稿");
  assert.equal(ui.confirmations.length,0);
  ui.open("playground","新题");
  await flush();
  assert.equal(ui.find("lab-system").value,"");
  assert.equal(ui.find("lab-prompt").value,"新题");
  assert.ok(ui.requests.every(r=>r.path==="/api/playground" && !r.body));
  assert.equal(ui.storage.writes,0);
});

test("confirm once before POST, keep the session out of JSON and render only matching usage",async()=>{
  const delayed=Promise.withResolvers();
  const ui=lab({fetch:o=>o.method?delayed.promise:response(enabled)});
  ui.open("playground","  hi  ");
  await flush();
  ui.edit("lab-temperature","0");
  ui.edit("lab-top-p","0.9");
  ui.edit("lab-limit","32");
  ui.view.allow=false;
  await ui.click("lab-send");
  assert.equal(ui.requests.length,1);
  assert.match(ui.confirmations[0],/sample · localhost:8080 · openai/);
  ui.view.allow=true;
  const first=ui.click("lab-send");
  await ui.find("lab-send").onclick();
  assert.equal(ui.requests.length,2);
  const req=ui.requests.at(-1);
  assert.equal(req.path,"/api/playground?lang=en");
  assert.equal(req.method,"POST");
  assert.equal(req.redirect,"error");
  assert.equal(req.headers["X-Playground-Session"],"test-session");
  assert.equal(req.headers["Content-Type"],"application/json");
  assert.deepEqual(JSON.parse(req.body),{confirm:true,prompt:"  hi  ",temperature:0,top_p:.9,max_tokens:32});
  delayed.resolve(reply("<img src=x>"));
  await first;
  assert.match(ui.text(),/<img src=x>.*1 call · 80 ms · Input tokens 0 · Output tokens —/);
  assert.doesNotMatch(ui.text(),/test-session/);
  assert.equal(ui.storage.writes,0);
  ui.edit("lab-prompt","edited");
  assert.doesNotMatch(ui.text(),/<img src=x>/);
});

test("returning to the same Playground or declining to replace a prompt preserves the reply and cost",async()=>{
  let session="one",settings=enabled;
  const ui=lab({fetch:o=>o.method?reply("ANSWER123"):response(settings,200,session)});
  ui.open("playground","hello");
  await flush();
  await ui.click("lab-send");
  ui.open("settings");
  await flush();
  ui.open("playground");
  await flush();
  assert.match(ui.text(),/ANSWER123.*1 call · 80 ms/);
  ui.view.allow=false;
  ui.click("Use example");
  assert.equal(ui.find("lab-prompt").value,"hello");
  assert.match(ui.text(),/ANSWER123.*1 call · 80 ms/);
  assert.equal(ui.requests.filter(r=>r.method).length,1);
  assert.equal(ui.storage.writes,0);
  ui.view.allow=true;
  for (const change of [()=>{session="two";},()=>{settings={...enabled,model:"another"};},()=>{settings={enabled:false};}]) {
    change();
    ui.open("playground");
    assert.equal(ui.find("lab-send").disabled,true);
    await flush();
    assert.doesNotMatch(ui.text(),/ANSWER123|Reply received/);
    assert.equal(ui.find("lab-send").disabled,!settings.enabled);
    if (settings.enabled) await ui.click("lab-send");
  }
});

test("returning during a pending request keeps waiting without making a second call",async()=>{
  const delayed=Promise.withResolvers();
  const ui=lab({fetch:o=>o.method?delayed.promise:response(enabled)});
  ui.open("playground","original");
  await flush();
  const sent=ui.click("lab-send");
  ui.open("settings");
  await flush();
  ui.view.allow=false;
  ui.open("playground","different");
  assert.equal(ui.find("lab-prompt").value,"original");
  assert.equal(ui.find("lab-prompt").disabled,true);
  assert.equal(ui.requests.find(r=>r.method).signal.aborted,false);
  delayed.resolve(reply("complete"));
  await sent;
  assert.match(ui.text(),/complete.*1 call/);
  assert.equal(ui.requests.filter(r=>r.method).length,1);
  ui.edit("lab-temperature","0.5");
  assert.doesNotMatch(ui.text(),/complete/);
});

test("a late reply cannot overwrite another draft or a stopped request",async()=>{
  for (const next of ["stop","report"]) {
    const delayed=Promise.withResolvers();
    const ui=lab({fetch:o=>o.method?delayed.promise:response(enabled)});
    ui.open("playground","old");
    await flush();
    const first=ui.click("lab-send");
    const signal=ui.requests.at(-1).signal;
    if (next==="stop") ui.click("Stop waiting");
    else {
      ui.open(next);
      ui.open("playground","new");
    }
    assert.equal(signal.aborted,true);
    delayed.resolve(reply("stale"));
    await first;
    assert.doesNotMatch(ui.text(),/stale/);
    assert.equal(ui.find("lab-prompt").disabled,false);
    if (next==="stop") assert.match(ui.text(),/Stopped waiting/);
    else assert.equal(ui.find("lab-prompt").value,"new");
  }
});

test("a missing or expired session needs new configuration and new consent without retrying a POST",async()=>{
  let session=null;
  const ui=lab({fetch:o=>o.method?response({error:"expired"},403):response(enabled,200,session)});
  ui.open("playground","draft");
  await flush();
  assert.equal(ui.find("lab-send").disabled,true);
  assert.match(ui.text(),/Settings unavailable/);
  session="new";
  await ui.click("Retry");
  await ui.click("lab-send");
  assert.equal(ui.find("lab-send").disabled,true);
  ui.click("Reload settings");
  await flush();
  assert.equal(ui.find("lab-send").disabled,false);
  assert.equal(ui.find("lab-prompt").value,"draft");
  assert.equal(ui.requests.filter(o=>o.method).length,1);
});

test("parameter validation respects code points and protocol-specific limits before asking for consent",async()=>{
  const ui=lab({fetch:()=>response({...enabled,protocol:"anthropic"})});
  ui.open("playground","🙂".repeat(4096));
  await flush();
  assert.equal(ui.find("lab-send").disabled,false);
  for (const [input,bad,ok] of [
    ["lab-prompt","  ","hello"],["lab-prompt","x".repeat(4097),"hello"],
    ["lab-system","x".repeat(2049),""],["lab-limit","1.5","512"],
    ["lab-top-p","0",""],["lab-temperature","1.1","0"]
  ]) {
    ui.edit(input,bad);
    assert.equal(ui.find("lab-send").disabled,true,input);
    ui.edit(input,ok);
    assert.equal(ui.find("lab-send").disabled,false,input);
  }
  ui.edit("lab-top-p",".8");
  await ui.find("lab-send").onclick();
  assert.match(ui.text(),/For Anthropic/);
  assert.equal(ui.confirmations.length,0);
});

test("settings only reads public status and exposes no credential or target inputs",async()=>{
  const ui=lab({fetch:()=>response(enabled)});
  ui.open("settings");
  await flush();
  assert.match(ui.text(),/Enabled.*localhost:8080/);
  assert.doesNotMatch(ui.text(),/test-session/);
  assert.ok(!ui.controls().some(tag=>["input","textarea","select"].includes(tag)));
  await ui.click("Copy command");
  assert.match(ui.copies[0],/EVAL_MODEL_KEY='' .*\npython3 -m agent_eval serve --playground --db :memory: --lang en/);
  ui.click("切换到中文");
  assert.equal(ui.roots.language.clicked,true);
  ui.click("Open Playground");
  await flush();
  assert.ok(ui.requests.every(o=>!o.body));
  assert.match(ui.text(),/Request preview/);
});

test("late settings cannot enable sending after the current server reports offline",async()=>{
  const stale=Promise.withResolvers();
  let first=true;
  const ui=lab({fetch:()=>first?stale.promise:response({enabled:false})});
  ui.open("playground","draft");
  ui.open("prompts");
  first=false;
  ui.open("playground");
  await flush();
  stale.resolve(response(enabled));
  await flush();
  assert.match(ui.text(),/Offline preview/);
  assert.doesNotMatch(ui.text(),/localhost/);
  assert.equal(ui.find("lab-send").disabled,true);
  assert.equal(ui.find("lab-prompt").value,"draft");
});

test("server errors are visible but network and clipboard exceptions never echo sensitive content",async()=>{
  let fail=false;
  const ui=lab({fetch:o=>{
    if (!o.method) return response(enabled);
    if (fail) throw Error("private-transport-detail");
    return response({error:"Wait for the active request to finish."},429);
  }});
  ui.open("playground","draft");
  await flush();
  await ui.click("lab-send");
  assert.match(ui.text(),/Wait for the active request/);
  fail=true;
  await ui.click("lab-send");
  assert.match(ui.text(),/No valid reply/);
  assert.equal(ui.find("lab-prompt").disabled,false);
  ui.view.navigator.clipboard.writeText=()=>{throw Error("private-clipboard-detail");};
  await ui.click("Copy JSON");
  assert.match(ui.text(),/Clipboard unavailable/);
  assert.doesNotMatch(ui.text(),/private-|test-session/);
  assert.equal(ui.requests.length,3);
});
