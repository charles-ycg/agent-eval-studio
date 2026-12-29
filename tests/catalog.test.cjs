const {test}=require("node:test");
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const {runInNewContext}=require("node:vm");

const read=path=>readFileSync(require.resolve("../agent_eval/"+path),"utf8");
const script=read("ui/catalog.js");
const regression=read("datasets/cli-regression.json");
const creative=read("datasets/creative-prompts.json");

function catalog(api,english=false) {
  function node(tag,cls,...children) {
    return {
      tag,cls,children,
      append(...parts){this.children.push(...parts);},
      replaceChildren(...parts){this.children=parts;},
      setAttribute(key,value){this[key]=value;},
      get firstChild(){return this.children[0];},
      get textContent(){return this.children.map(child=>child.textContent??child).join("");},
      set textContent(value){this.children=[value];},
      set innerHTML(value){assert.fail("Unexpected HTML insertion");}
    };
  }
  const host=node("div");
  const downloads=[],views=[],calls=[],copies=[];
  const clipboard={writeText:text=>copies.push(text)};
  const window={};
  runInNewContext(script,{
    window,URL,node,english,t:(zh,en)=>english?en:zh,
    $:id=>id==="catalogBody"?host:null,
    api:(...args)=>{calls.push(args);return api(...args);},
    button:(label,onclick,cls)=>Object.assign(node("button",cls,label),{onclick}),
    download:(...args)=>downloads.push(args),navigate:(...args)=>views.push(args),
    navigator:{clipboard}
  });
  function all(tag,parent=host) {
    return parent.children.flatMap(child=>child.tag ?
      [...(child.tag===tag?[child]:[]),...all(tag,child)] : []);
  }
  return {host,all,open:window.StudioCatalog.open,calls,copies,downloads,views,clipboard};
}

const sample={id:"gsm8k",name:"GSM8K",source:"https://example.org/test.jsonl",count:1319,
  version:"v1",license:"MIT",bytes:749738,sha256:"a".repeat(64),split:"test",download:true};

test("public entries only copy prepare commands and C-Eval requires a local file",async()=>{
  const rows=[sample,{...sample,id:"ceval-val",name:"C-Eval",download:false}];
  const view=catalog(()=>JSON.stringify(rows));
  assert.deepEqual(view.calls,[]);
  await view.open("public");
  assert.match(view.host.textContent,/1,319 题/);
  assert.ok(view.host.textContent.includes(sample.sha256));
  assert.deepEqual(view.copies,[]);
  for (const button of view.all("button")) await button.onclick();
  assert.deepEqual(view.copies,[
    "python3 -m agent_eval model prepare gsm8k --download --limit 8 --seed 42 --output gsm8k.json",
    "python3 -m agent_eval model prepare ceval-val --source PATH --limit 8 --seed 42 --output ceval-val.json"
  ]);
  assert.deepEqual(view.calls,[["/api/model/catalog",undefined,true]]);
  assert.deepEqual(view.downloads,[]);
});

test("regression rows preserve choices, structured answers and the original download",async()=>{
  const view=catalog(()=>regression,true);
  await view.open("regression");
  const data=JSON.parse(regression);
  assert.equal(view.all("details").length,12);
  assert.match(view.host.textContent,/Answer key/);
  assert.ok(view.host.textContent.includes(data.source));
  for (const item of data.items) {
    assert.ok(view.host.textContent.includes(item.prompt));
    assert.ok(view.host.textContent.includes(item.metric==="json"?JSON.stringify(item.answer):item.answer));
    for (const choice of item.choices||[]) assert.ok(view.host.textContent.includes(choice));
  }
  assert.ok(view.all("ol").every(list=>list.type==="A"));
  view.all("button")[0].onclick();
  assert.deepEqual(view.downloads,[[regression,"cli-regression.json"]]);
  assert.deepEqual(view.calls,[["/api/library/regression",undefined,true]]);
});

test("creative prompts expose rubrics and sources but only prefill the prompt in the editor",async()=>{
  const view=catalog(()=>creative);
  await view.open("creative");
  assert.deepEqual(view.views,[]);
  const items=JSON.parse(creative).items;
  const rows=view.all("details");
  assert.equal(rows.length,6);
  rows.forEach((row,i)=>{
    for (const point of items[i].rubric) assert.ok(row.textContent.includes(point));
    const link=view.all("a",row)[0];
    assert.equal(link.href,items[i].source.url);
    assert.equal(link.rel,"noopener noreferrer");
    view.all("button",row)[0].onclick();
  });
  assert.deepEqual(view.views,items.map(item=>["playground",item.prompt]));
  view.all("button")[0].onclick();
  assert.deepEqual(view.downloads,[[creative,"creative-prompts.json"]]);
  assert.deepEqual(view.calls,[["/api/library/creative",undefined,true]]);
});

test("switching sections ignores stale errors and data, leaving the page cancels pending work",async()=>{
  const pending=[];
  const view=catalog(()=>new Promise((resolve,reject)=>pending.push({resolve,reject})));
  const first=view.open("public"),second=view.open("creative"),third=view.open("regression");
  pending[2].resolve(regression);
  await third;
  const shown=view.host.firstChild;
  pending[0].reject(Error("old error"));
  pending[1].resolve(creative);
  await Promise.all([first,second]);
  assert.equal(view.host.firstChild,shown);
  const last=view.open("creative");
  await view.open(null);
  view.host.replaceChildren("custom");
  pending[3].resolve(creative);
  await last;
  assert.equal(view.host.textContent,"custom");
  assert.equal(view.calls.length,4);
});

test("unsafe source URLs and command IDs are rejected, retry can recover",async()=>{
  const entries=[{...sample,source:"javascript:alert(1)"},{...sample,id:"gsm8k; echo bad"},sample];
  const view=catalog(()=>JSON.stringify([entries.shift()]));
  await view.open("public");
  for (let i=0;i<2;i++) {
    assert.equal(view.host.firstChild.role,"alert");
    assert.equal(view.all("a").length,0);
    await view.all("button")[0].onclick();
  }
  assert.equal(view.all("a")[0].href,sample.source);
});

test("blocked clipboard keeps the command visible and never reports success",async()=>{
  const view=catalog(()=>JSON.stringify([sample]),true);
  view.clipboard.writeText=async()=>{throw Error("Denied");};
  await view.open("public");
  await view.all("button")[0].onclick();
  assert.match(view.host.textContent,/prepare gsm8k.*Copy manually/);
  assert.equal(view.calls.length,1);
});
