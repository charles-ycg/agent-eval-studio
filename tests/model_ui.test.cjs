const {test}=require("node:test");
const assert=require("node:assert/strict");
const {createContext,runInContext}=require("node:vm");
const {readFileSync}=require("node:fs");
const {setImmediate:flush}=require("node:timers/promises");
const ui=name=>readFileSync(require.resolve("../agent_eval/ui/"+name),"utf8");
const html=ui("models.html"), script=ui("models.js");

const source='{"dataset":{"name":"sample","items":[]},"runs":[]}';
const row={id:"X",trial:1,category:"logic",metric:"choice",answer:"B",prompt:"<img onerror=bad()>",change:"single"};
const summary={total:2,correct:1,wrong:1,invalid:0,errors:0,accuracy:.5,macro_accuracy:.5,coverage:1,scored_accuracy:.5};
const base={name:"Reference",summary,groups:[{name:"logic",...summary}],usage:{},settings:{},
  rows:[{...row,text:"A",status:"wrong"},{...row,trial:2,text:"B",status:"correct"}]};
const other={...base,name:"Candidate",usage:{cost_usd:{n:1,total:0},input_tokens:{n:2,total:2010}},
  summary:{...summary,invalid:1,wrong:0},reliability:{k:2,any_pass:1,all_pass:0,scenarios:1},
  paired:{regressed:1,fixed:1,comparable:2,inconclusive:0,delta_pp:0},
  rows:[{...row,trial:2,text:"B. extra",status:"invalid",change:"regressed"},
        {...row,text:"B",status:"correct",change:"fixed"}]};
const preview={dataset:{name:"Test",split:"dev",version:"1",count:1,sha256:"abc"},runs:[base,other]};
const response=value=>({ok:true,text:async()=>typeof value==="string"?value:JSON.stringify(value)});
const file=(text,name="input.json")=>({name,size:Buffer.byteLength(text),arrayBuffer:async()=>new TextEncoder().encode(text).buffer});

async function start(search="?lang=en") {
  const elements=new Map(), calls=[], downloads=[];
  function element() {
    return {
      children:[],style:{},value:"",selectedIndex:0,files:[],
      append(...items){this.children.push(...items);},
      replaceChildren(...items){this.children=items;},
      setAttribute(key,value){this[key]=value;},
      get textContent(){return this.children.map(x=>x.textContent??x).join(" ");},
      set textContent(value){this.children=[value];},
      set innerHTML(value){assert.fail("Rendered untrusted HTML");},
      showModal(){this.open=true;},close(){this.open=false;},reset(){this.cleared=true;},
      focus(){this.focused=true;},scrollIntoView(){}
    };
  }
  for (const [,id,attrs] of html.matchAll(/\sid="([^"]+)"([^>]*)>/g))
    elements.set(id,Object.assign(element(),{hidden:attrs.includes("hidden"),disabled:attrs.includes("disabled")}));
  const get=id=>{assert.ok(elements.has(id),id);return elements.get(id);};
  const tabs=[...html.matchAll(/data-panel="(\w+)"/g)].map(([,panel])=>Object.assign(element(),{dataset:{panel}}));
  const links=[...html.matchAll(/<nav\b[^>]*>([\s\S]*?)<\/nav>/g)].flatMap(
    ([,nav])=>[...nav.matchAll(/<a href="([^"]+)"/g)].map(([,href])=>Object.assign(element(),{href})));
  const document={documentElement:{},getElementById:get,createElement:element,
    querySelectorAll:query=>query==="[data-panel]" ? tabs : query==="header nav a" ? links : []};
  const location={search};
  const view=createContext({document,location,URLSearchParams,TextEncoder,TextDecoder,
    history:{replaceState(_,title,path){location.path=path;}},
    Option:class {constructor(text,value){this.textContent=text;this.value=value;}},
    fetch:async(path,options)=>{
      calls.push([path,options.body]);
      return response(path.includes("preview") ? preview : source);
    }});
  runInContext(script,view);
  view.download=(text,name)=>downloads.push({text,name});
  await flush();
  assert.equal(get("error").hidden,true,get("error").textContent);
  return {get,view,calls,downloads,tabs,links};
}

test("offline preview pairs by ID and trial, shows losses first and drills into fixes",async()=>{
  const {get,calls,tabs}=await start();
  assert.deepEqual(calls,[["/api/model/demo",undefined],["/api/model/preview?lang=en",source]]);
  assert.equal(get("results").hidden,false);
  assert.match(get("board").textContent,/2,010 \/ —.*0 \(1\/2\)/);
  assert.match(get("detail").textContent,/Trial 2.*Regressed.*<img onerror=bad\(\)>.*Correct B.*Invalid format B. extra/);
  get("changes").children.find(x=>x.textContent==="Fixed 1").onclick();
  assert.equal(get("count").textContent,"1/2");
  assert.match(get("detail").textContent,/Trial 1.*Wrong A.*Correct B/);
  tabs[1].onclick();
  assert.match(get("board").textContent,/logic.*50.0%.*Macro average.*50.0%/);
  tabs[2].onclick();
  assert.match(get("board").textContent,/recorded \/ total trials/);
  tabs[3].onclick();
  assert.match(get("board").textContent,/SHA-256.*2 trials.*any 1\/1.*all 0\/1/);
  get("search").value="missing";
  get("search").oninput();
  assert.match(get("detail").textContent,/No matching/);
  get("detail").children[0].children[1].onclick();
  assert.equal(get("count").textContent,"2/2");
});

test("switching the inspected run keeps the same trial after a change in row order",async()=>{
  const {get}=await start();
  assert.match(get("detail").textContent,/Trial 2/);
  get("run").selectedIndex=0;
  get("run").onchange();
  assert.match(get("detail").textContent,/Trial 2.*Reference Correct B/);
  assert.doesNotMatch(get("detail").textContent,/Candidate/);
  get("run").selectedIndex=1;
  get("run").onchange();
  assert.match(get("detail").textContent,/Trial 2.*Regressed.*Candidate/);
});

test("CLI startup reads only the supplied file, then replay and language links switch back to the sample",async()=>{
  const {get,calls,view}=await start("?input=1");
  assert.deepEqual(calls,[["/input.json",undefined],["/api/model/preview",source]]);
  assert.equal(get("language").href,"/models?input=1&lang=en");
  await get("demo").onclick();
  assert.equal(get("language").href,"/models?lang=en");
  assert.equal(view.location.path,"/models");
  assert.equal(get("origin").textContent,"离线示例");
});

test("raw exports preserve JSON types across grouped imports, separately from scores and sample downloads",async()=>{
  const {get,calls,downloads}=await start();
  const first='{"id":9007199254740993,"value":1.0}',second='{"id":"X"}';
  const target={files:[file(first),file("["+second+"]")]};
  await get("files").onchange({target});
  assert.equal(target.value,"");
  const joined="["+first+","+second+"]";
  assert.equal(calls.at(-1)[1],joined);
  for(const id of ["raw","scores","sampleRuns","sampleSet"]) get(id).onclick();
  assert.deepEqual(downloads.slice(0,3),[
    {name:"model-runs.json",text:joined},{name:"model-scores.json",text:JSON.stringify(preview)},
    {name:"studio-mini-runs.json",text:source}]);
  assert.deepEqual(JSON.parse(downloads[3].text),{name:"sample",items:[]});
});

function localScore(get,dataset,files,protocol="offline") {
  get("guide").showModal();
  get("protocol").value=protocol;
  get("datasetFile").files=dataset ? [dataset] : [];
  get("predictionFiles").files=files;
  get("attachForm").onchange();
  return get("attachForm").onsubmit({preventDefault(){}});
}

test("leaving a file preview or replaying the demo requires confirmation and cancel keeps the raw export",async()=>{
  for (const search of ["","?lang=en"]) {
    const {view,get,links,calls,downloads}=await start(search);
    const messages=[];
    view.confirm=message=>{messages.push(message);return false;};
    assert.deepEqual(links.map(link=>link.href),["/","/models"]);
    await get("demo").onclick();
    assert.equal(messages.length,0);
    const raw='{"custom":true}';
    view.fetch=async(path,options)=>{
      calls.push([path,options.body]);
      return response(path.includes("preview") ? preview : path.includes("attach") ? raw : source);
    };
    if (search) await view.score([file(raw)]);
    else await localScore(get,file("[{}]"),[file("[{}]")]);
    const total=calls.length;
    for (const link of [...links,get("language")]) {
      assert.equal(link.onclick({ctrlKey:true}),true);
      assert.equal(link.onclick({}),false);
    }
    await get("demo").onclick();
    assert.equal(calls.length,total);
    assert.equal(messages.length,4);
    assert.match(messages[0],search ? /export.*raw/i : /导出.*原始运行/);
    get("raw").onclick();
    assert.equal(downloads[0].text,raw);
    view.confirm=()=>true;
    await get("demo").onclick();
    assert.equal(get("origin").textContent,search?"Offline demo":"离线示例");
    view.confirm=()=>assert.fail("No imported preview remains");
    await get("demo").onclick();
  }
});

test("model import diagnostics keep item numbers, method hints and unknown errors as plain text",async()=>{
  const {view,get}=await start("");
  const wrongFile="Use a raw model run, not a score report. Try 'agent-eval model demo'.";
  const unknown="Prediction 3: <img onerror=bad()> check duplicate IDs elsewhere.";
  for (const [error,reason] of [
    [wrongFile,/原始运行文件.*评分报告.*数据集与接入/],
    ["Provide name, version, split and a nonempty items array. Check dataset metadata.",/name.*version.*split.*items/],
    ["Item 13: check the unique id, category, prompt, metric, answer and choices.",/第 13 题.*id.*唯一.*category.*prompt/],
    ["Every question must have a prediction or explicit error for each trial.",/每题.*error/],
    ["Prediction 2: check duplicate IDs and use contiguous trials starting at 1.",/第 2 条回答.*id.*trial.*重复.*1/],
    ["Prediction 5: supply an existing id and exactly one text or error code.",/第 5 条回答.*id.*text.*error/],
    ["Prediction 6: supply an existing id and exactly one option_logprobs or error code.",/第 6 条回答.*id.*option_logprobs.*error/],
    ["Choice likelihood requires only multiple-choice questions.",/选项得分.*选择题.*实际回答/],
    ["Compare generated answers and conditional likelihoods in separate reports.",/实际回答.*选项得分.*分开/],
    ["Raw choice likelihood uses a fixed prefix without generation settings.",/选项得分.*repeats/],
    ["Unknown protocol. Import saved answers with model attach.",/数据集与接入.*实际回答.*选项得分/],
    ["Check the number of options and the total probability mass of option_logprobs.",/option_logprobs.*每个选项.*概率.*1/],
    ["Preview exceeds 5,000 predictions or 8 MiB of expanded questions. Use model score.",/5,000.*8 MiB.*model score/]
  ]) {
    view.fetch=async()=>({ok:false,status:400,json:async()=>({error})});
    await view.score([file(source)]);
    assert.match(get("error").textContent,reason);
  }
  view.fetch=async()=>({ok:false,status:400,json:async()=>({error:unknown})});
  await localScore(get,file("[{}]"),[file("[{}]")]);
  assert.equal(get("attachError").textContent,unknown);
  assert.equal(get("attachError").focused,true);
  const en=await start();
  en.view.fetch=async()=>({ok:false,status:400,json:async()=>({error:wrongFile})});
  await en.view.score([file(source)]);
  assert.equal(en.get("error").textContent,wrongFile);
  en.view.fetch=async()=>({ok:false,status:400,json:async()=>({error:"Choice likelihood requires only multiple-choice questions."})});
  await en.view.score([file(source)]);
  assert.match(en.get("error").textContent,/Option scores.*multiple-choice.*Generated answers/);
  en.view.fetch=async()=>({ok:false,status:502,json:async()=>null});
  await en.view.score([file(source)]);
  assert.equal(en.get("error").textContent,"Local request failed · HTTP 502");
});

test("invalid JSON excludes file contents and oversized requests give an actionable limit",async()=>{
  const {view,get,calls}=await start("");
  await view.score([file('{\n"private": "secret",\n}',"bad.json")]);
  assert.match(get("error").textContent,/bad.json.*JSON.*第 3 行/);
  assert.doesNotMatch(get("error").textContent,/private|secret/);
  await view.score([file("secret")]);
  assert.match(get("error").textContent,/input.json.*JSON.*检查/);
  assert.doesNotMatch(get("error").textContent,/secret/);
  await localScore(get,file("[{}]"),[file('{}\nsecret',"bad.jsonl")]);
  assert.match(get("attachError").textContent,/bad.jsonl.*第 2 行.*JSON/);
  assert.doesNotMatch(get("attachError").textContent,/secret/);
  await view.score([{size:2097153}]);
  assert.match(get("error").textContent,/2 MiB.*命令行/);
  assert.equal(calls.length,2);
  view.fetch=async()=>({ok:false,status:413});
  await localScore(get,file("[{}]"),[file("[{}]")]);
  assert.match(get("attachError").textContent,/2 MiB.*命令行/);
});

test("separate uploads preserve JSONL rows, names, precision and the exact fingerprinted replay",async()=>{
  const {view,get,calls,downloads}=await start();
  const item='{"id":"q","answer":[9007199254740993,1.0]}', prediction='{"id":"q","text":"ok"}';
  const marked='{"runs":[{"dataset_sha256":"abc"}]}';
  view.fetch=async(path,{body})=>{
    calls.push([path,body]);
    return response(path.includes("attach") ? marked : preview);
  };
  const data=file("\uFEFF"+item+"\r\n\r\n","dataset.jsonl");
  await localScore(get,data,[file("["+prediction+"]",'A.1".json'),file(prediction+"\n","B.JSONL")]);
  assert.equal(calls[2][0],"/api/model/attach?lang=en");
  assert.ok(calls[2][1].includes("["+item+"]"));
  const payload=JSON.parse(calls[2][1]);
  assert.deepEqual(payload.runs,[{name:'A.1"',predictions:[JSON.parse(prediction)]},{name:"B",predictions:[JSON.parse(prediction)]}]);
  assert.equal(payload.protocol,"offline");
  assert.deepEqual(calls[3],["/api/model/preview?lang=en",marked]);
  assert.match(get("runNames").textContent,/A.1" → B/);
  assert.equal(get("guide").open,false);
  assert.equal(get("attachFields").disabled,false);
  get("raw").onclick();
  assert.deepEqual(downloads.at(-1),{name:"model-runs.json",text:marked});
});

test("local scores pass choice likelihood and duplicate fields unmodified for server validation",async()=>{
  const {view,get,calls}=await start("");
  const raw='{"id":"q","id":"duplicate","option_logprobs":[-1.0,-1.01]}';
  view.fetch=async(path,{body})=>{
    calls.push([path,body]);
    return {ok:false,status:400,json:async()=>({error:"重复字段"})};
  };
  await localScore(get,file('{"items":[]}'),[file(raw,"scores.jsonl")],"choice-likelihood");
  assert.equal(calls.at(-1)[0],"/api/model/attach");
  assert.ok(calls.at(-1)[1].includes(raw));
  assert.equal(JSON.parse(calls.at(-1)[1]).protocol,"choice-likelihood");
  assert.equal(get("attachError").textContent,"重复字段");
  assert.equal(get("sampleFiles").hidden,true);
  assert.equal(get("guide").open,true);
  assert.equal(get("attachFields").disabled,false);
  assert.equal(get("origin").textContent,"离线示例");
});

test("bad lines, missing inputs, duplicate names and oversized combined inputs stay in the dialog",async()=>{
  const {get,calls}=await start();
  const dataset=file("[{}]"), answers=file("[{}]","answer.json");
  for (const [data,files,reason] of [
    [undefined,[answers],/Choose a dataset/],
    [dataset,[],/Choose a dataset/],
    [dataset,[answers,file("{}","answer.jsonl")],/distinct/],
    [dataset,[file('{}\n \n{bad}',"bad.jsonl")],/bad.jsonl.*line 3/],
    [dataset,[file("{}")],/prediction array/],
    [dataset,[{name:"large.json",size:2097152}],/2 MiB/],
    [dataset,[file(" ".repeat(2097144)+"[{}]")],/2 MiB/]
  ]) {
    await localScore(get,data,files);
    assert.match(get("attachError").textContent,reason);
    assert.equal(get("attachError").hidden,false);
    assert.equal(get("guide").open,true);
  }
  assert.equal(calls.length,2);
});

test("closing a pending local score protects the previous preview and exports",async()=>{
  const {view,get,downloads}=await start();
  const slow=Promise.withResolvers();
  view.fetch=path=>path.includes("attach") ? Promise.resolve(response(source)) : slow.promise;
  const pending=localScore(get,file("[{}]"),[file("[{}]")]);
  await flush();
  assert.equal(get("attachFields").disabled,true);
  get("guide").close();
  get("guide").onclose();
  slow.resolve(response({...preview,dataset:{...preview.dataset,name:"stale"}}));
  await pending;
  assert.doesNotMatch(get("dataset").textContent,/stale/);
  assert.equal(get("exportJSON").disabled,false);
  get("raw").onclick();
  assert.equal(downloads[0].text,source);
});

test("downloadable sample answers come directly from each bundled run",async()=>{
  const {view,get,downloads}=await start();
  const demo=require("../agent_eval/model_demo.json");
  view.fetch=async path=>response(path.includes("demo")?demo:preview);
  await get("demo").onclick();
  for (const button of get("samplePredictions").children) button.onclick();
  assert.deepEqual(downloads.map(d=>JSON.parse(d.text)),demo.runs.map(r=>r.predictions));
  assert.deepEqual(downloads.map(d=>d.name),demo.runs.map(r=>r.name+".json"));
});

test("request failures stay distinct from format errors, even without usage or another run",async()=>{
  const {view,get}=await start();
  const failure={...base,summary:{...summary,errors:1,wrong:0,coverage:.5},rows:[
    {...row,status:"error",error:"http_429",text:null},base.rows[1]]};
  view.fetch=async()=>response({...preview,runs:[failure]});
  await view.score([file(source)]);
  assert.equal(get("runLabel").hidden,true);
  assert.match(get("detail").textContent,/Request error http_429/);
  assert.doesNotMatch(get("detail").textContent,/Invalid format|Empty reply/);
  assert.match(get("board").textContent,/50.0%.*50.0%.*—/);
});

test("choice likelihood keeps precise conditional scores and marks a top tie as undecided",async()=>{
  const {view,get}=await start();
  const run={...base,protocol:"choice-likelihood",summary:{...summary,errors:1,wrong:0,coverage:.5},
    rows:[{...row,status:"error",error:"tied_options",text:null,option_logprobs:[-1,-1]},
          {...row,trial:2,text:"B",status:"correct",option_logprobs:[-1.00000002,-1.00000001]}]};
  view.fetch=async()=>response({...preview,runs:[run]});
  await view.score([file(source)]);
  assert.match(get("origin").textContent,/Option scores/);
  assert.match(get("legend").textContent,/Unscored/);
  assert.match(get("detail").textContent,/Unscored Highest scores tied.*Higher scores.*log probabilities.*A  -1 B  -1/);
  assert.doesNotMatch(get("detail").textContent,/Request error|Selected|Empty reply/);
  get("list").children[1].onclick();
  assert.match(get("detail").textContent,/Selected B.*A  -1.00000002 B  -1.00000001/);
  view.fetch=async()=>response(preview);
  await view.score([file(source)]);
  assert.match(get("legend").textContent,/Request error/);
  assert.doesNotMatch(get("detail").textContent,/log probabilities|Selected/);
  const zh=await start("");
  zh.view.fetch=async()=>response({...preview,runs:[run]});
  await zh.view.score([file(source)]);
  assert.match(zh.get("origin").textContent,/选项得分/);
  assert.match(zh.get("detail").textContent,/最高分并列.*分数越高.*A  -1 B  -1/);
});

test("malformed, oversized and rejected uploads leave the prior preview intact",async()=>{
  const {view,get,calls}=await start();
  const invalid={name:"encoded.json",size:1,arrayBuffer:async()=>Uint8Array.of(255).buffer};
  const maximum=file(" ".repeat(2097148)+"{}");
  for (const files of [[file("{")],[file("[]")],[{size:2097153}],[maximum,file("{}")],[invalid],[file("{},{}"),file("{}")]]) {
    await view.score(files);
    assert.equal(get("error").hidden,false);
  }
  assert.equal(calls.length,2);
  view.fetch=async()=>({ok:false,status:400,json:async()=>({error:"Incompatible datasets"})});
  await view.score([file(source)]);
  assert.equal(get("error").textContent,"Incompatible datasets");
  assert.equal(get("origin").textContent,"Offline demo");
  assert.match(get("detail").textContent,/Regressed/);
});

test("late previews cannot overwrite a newer import",async()=>{
  const {view,get}=await start();
  const slow=Promise.withResolvers();
  view.fetch=()=>slow.promise;
  const pending=view.score([file(source)]);
  await flush();
  view.fetch=async()=>response({...preview,dataset:{...preview.dataset,name:"Newest"}});
  await view.score([file(source)]);
  slow.resolve(response(preview));
  await pending;
  assert.match(get("dataset").textContent,/Newest/);
});

test("catalog commands distinguish bundled, downloadable and file-only sources",async()=>{
  const {view,get}=await start();
  view.fetch=async path=>{
    assert.equal(path,"/api/model/catalog");
    return response([{id:"studio-mini"},{id:"gsm8k"},{id:"ceval-val",download:false}]
      .map(entry=>({...entry,name:entry.id,count:2,license:"Example"})));
  };
  await get("connect").onclick();
  const box=get("catalog"),select=box.children[0];
  assert.match(box.textContent,/Example.*prepare studio-mini --output dataset.json/);
  select.selectedIndex=1;
  select.onchange();
  assert.match(box.textContent,/prepare gsm8k --download --limit 8 --seed 42/);
  select.selectedIndex=2;
  select.onchange();
  assert.match(box.textContent,/prepare ceval-val --source PATH --limit 8 --seed 42/);
  assert.doesNotMatch(box.textContent,/--download/);
});

test("perplexity is loaded on demand and cannot replace the answer report",async()=>{
  const {view,get,downloads}=await start();
  const summary={model:"Sample",context:"raw",sha256:"hash",tokenizer:"T",groups:[],
    segments:1,tokens:2,nll_nats:2,loss_nats:1,perplexity:Math.E};
  const calls=[];
  view.fetch=async(path,options)=>{
    calls.push([path,options.body]);
    return response(path.includes("language-demo") ? source : summary);
  };
  await get("openPpl").onclick();
  await get("pplFile").onchange({target:{files:[file("{}")]}});
  assert.deepEqual(calls,[["/api/model/language-demo",undefined],["/api/model/ppl?lang=en",source],["/api/model/ppl?lang=en","{}"]]);
  assert.match(get("likelihood").textContent,/Total loss.*Mean loss.*PPL.*2\.0000.*1\.0000.*2\.7183/);
  get("pplRaw").onclick();
  get("pplExport").onclick();
  assert.deepEqual(downloads,[{name:"likelihood.json",text:"{}"},{name:"perplexity.json",text:JSON.stringify(summary)}]);
  assert.match(get("detail").textContent,/Regressed/);
  const zh=await start("");
  zh.view.fetch=async path=>response(path.includes("language-demo") ? source : summary);
  await zh.get("openPpl").onclick();
  assert.match(zh.get("likelihood").textContent,/总损失.*平均损失.*困惑度.*2\.0000.*1\.0000.*2\.7183/);
});
