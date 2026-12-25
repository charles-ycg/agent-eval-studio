const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {runInNewContext} = require("node:vm");

const script = readFileSync(require.resolve("../agent_eval/ui/replay.js"), "utf8");

function replay(run, english = true) {
  let resize;
  const jumps = [];
  function element(tag) {
    return {
      tag, children: [], style: {setProperty(k, v) { this[k] = v; }},
      append(...items) { this.children.push(...items); },
      replaceChildren(...items) { this.children = items; },
      get lastChild() { return this.children.at(-1); },
      get textContent() { return this.children.map(c => c.textContent ?? c).join(" "); },
      set textContent(value) { this.children = [value]; },
      setAttribute(key, value) { this[key] = value; },
      contains(child) { return this.children.includes(child); },
      focus() { document.activeElement = this; }
    };
  }
  const document = {createElement:element, createElementNS:(_, tag) => element(tag)};
  class ResizeObserver {
    constructor(callback) { resize = width => callback([{contentRect:{width}}]); }
    observe() {}
  }
  const context = {document, ResizeObserver};
  runInNewContext(script, context);
  const root = context.renderReplay(run, id => jumps.push(id), english);
  const all = (tag, node = root) => [node].filter(n => n.tag === tag || n.className === "replay-"+tag)
    .concat(...node.children.filter(c => c.tag).map(child => all(tag, child)));
  const one = tag => all(tag)[0];
  const key = (key, options = {}) => {
    let handled = false;
    root.onkeydown({key, preventDefault() { handled = true; }, ...options});
    return handled;
  };
  return {root, all, one, key, jumps, resize, document};
}

const events = [
  {agent:"Router", type:"dispatch", name:"lookup", data:{call_id:"a"}},
  {agent:"Router", type:"dispatch", name:"lookup", data:{call_id:"b"}},
  {agent:"Worker", type:"result", name:"lookup", data:{call_id:"b"}},
  {agent:"Worker", type:"result", name:"lookup", data:{call_id:"a"}}
];

test("draws only trace links, preserves receipt order and jumps to the chosen event", () => {
  const {one, all, jumps} = replay({events, checks:[{status:"fail", evidence:[2,3]}], lineage:{
    edges:[{kind:"call", source:1, target:4}, {kind:"call", source:2, target:3}],
    first_failure:2, failure_evidence:[2,3]
  }});
  assert.equal(all("path").length, 2);
  assert.equal(one("position").textContent, "2 / 4");
  assert.match(one("summary").textContent, /Cited by failed check/);
  assert.match(one("relation").textContent, /#2.*→ #3/);
  one("relation").onclick();
  assert.equal(one("position").textContent, "3 / 4");
  assert.match(one("summary").textContent, /Worker/);
  assert.match(one("data").textContent, /"b"/);
  all("event")[3].onclick();
  assert.match(one("relation").textContent, /#1.*→ #4/);
  assert.deepEqual(jumps, []);
  one("jump").onclick();
  assert.deepEqual(jumps, [4]);
});

test("old reports still replay without inventing links from order, IDs or check evidence", () => {
  const {all, one, root, key, jumps} = replay({events, complete:false,
    checks:[{status:"unknown", evidence:[3,4]}]}, false);
  assert.match(root.textContent, /采集未完成/);
  assert.match(root.textContent, /没有记录到关联/);
  assert.match(one("summary").textContent, /证据不足/);
  assert.doesNotMatch(root.textContent, /失败/);
  assert.equal(all("path").length, 0);
  assert.ok(key("Home"));
  assert.equal(all("step")[0].disabled, true);
  key("ArrowLeft");
  assert.equal(one("position").textContent, "1 / 4");
  all("step")[1].onclick();
  assert.equal(one("position").textContent, "2 / 4");
  assert.equal(key("ArrowLeft", {altKey:true}), false);
  assert.equal(key("Tab"), false);
  one("jump").onclick();
  assert.deepEqual(jumps, [2]);
});

test("windowed lanes retain focus and follow an off-screen link across a long run", () => {
  const long = Array(10000).fill(events[0]);
  const {all, one, key, jumps, resize, document} = replay({events:long, lineage:{
    edges:[{kind:"parent", source:1, target:10000}]
  }});
  resize(180);
  assert.ok(all("event").length <= 4);
  assert.equal(all("path").length, 0);
  one("relation").onclick();
  assert.equal(one("position").textContent, "10000 / 10000");
  assert.equal(all("step")[1].disabled, true);
  key("ArrowRight");
  key("ArrowLeft");
  resize(900);
  assert.ok(all("event").length <= 14);
  assert.equal(document.activeElement["aria-current"], "step");
  assert.ok(all("event").includes(document.activeElement));
  assert.match(document.activeElement.title, /^#9999 /);
  one("range").value = "5143";
  one("range").oninput();
  key("ArrowRight", {target:one("range")});
  one("jump").onclick();
  key("End");
  one("jump").onclick();
  assert.deepEqual(jumps, [5144, 10000]);
});

test("errors, unknown checks and unresolved links do not imply failure or successful recovery", () => {
  const {all, one, root} = replay({events, checks:[{status:"unknown", evidence:[2]}], lineage:{
    errors:[2,3], issues:[{event:2, code:"missing_call_id"}],
    edges:[{kind:"propagation",source:2,target:3}, {kind:"recovery",source:3,target:4},
      {kind:"parent",source:4,target:4}, {kind:"call",source:1,target:5}, {kind:"other",source:1,target:3}]
  }});
  assert.equal(all("path").length, 2);
  assert.match(one("summary").textContent, /Recorded error.*Unresolved link.*Inconclusive/);
  assert.doesNotMatch(root.textContent, /failed check/);
  assert.match(one("relation").textContent, /Recorded propagation/);
  one("relation").onclick();
  assert.match(root.textContent, /Recorded recovery/);
  assert.doesNotMatch(root.textContent, /recovered|passed/i);
});

test("empty and single-event traces have no fictitious steps and preserve JSON types as text", () => {
  const empty = replay({events:[]});
  assert.match(empty.root.textContent, /No events recorded/);
  assert.equal(empty.all("button").length, 0);
  const raw = JSON.rawJSON("9007199254740993");
  const {all,one} = replay({events:[{type:"tool",name:"<img src=x>",turn:0,data:{id:raw}}]});
  assert.equal(all("event").length, 1);
  assert.ok(all("step").every(b => b.disabled));
  assert.equal(all("img").length, 0);
  assert.match(one("summary").textContent, /No agent.*<img src=x>.*Turn 0/);
  assert.match(one("data").textContent, /"id":9007199254740993/);
});

test("uncited failures and unknown verdicts stay off unrelated events", () => {
  const {one, all} = replay({events, checks:[{status:"fail",evidence:[]},{status:"unknown",evidence:[]}]});
  assert.match(one("legend").textContent, /Failed check without.*Inconclusive check without/);
  assert.doesNotMatch(one("summary").textContent, /failed|inconclusive/i);
  assert.ok(all("event").every(node => !/failed|inconclusive/i.test(node.title)));
});

test("forks keep every link reachable and step controls transfer focus at either end", () => {
  const {all, one, jumps, document} = replay({events:[...events, ...events], lineage:{
    edges:[2,3,4,5,6,7,8].map(target => ({kind:"parent",source:1,target}))
  }});
  assert.equal(all("relation").length, 3);
  one("more").onclick();
  one("more").onclick();
  assert.equal(all("relation").length, 1);
  assert.match(one("relation").textContent, /#1 → #8/);
  one("relation").onclick();
  one("jump").onclick();
  assert.deepEqual(jumps, [8]);
  const [prev, next] = all("step");
  prev.onclick();
  next.focus();
  next.onclick();
  assert.equal(document.activeElement["aria-current"], "step");
  assert.match(document.activeElement.title, /^#8 /);
});

test("missing call IDs are distinct from a check failure and long payload previews are bounded", () => {
  const {one, root, jumps} = replay({events:[...events, {type:"result",name:"x",data:{s:"𠮷".repeat(100000)}}],
    lineage:{issues:[{event:5,code:"missing_call_id"}]}}, false);
  assert.match(one("summary").textContent, /缺少调用编号/);
  assert.doesNotMatch(root.textContent, /失败/);
  assert.ok(one("data").textContent.length < 602);
  assert.ok(one("data").textContent.isWellFormed());
  one("jump").onclick();
  assert.deepEqual(jumps, [5]);
});

test("a reader's short answer takes precedence over a long model request", () => {
  const {one, jumps} = replay({events:[{agent:"Reader",type:"handoff",name:"Vote",
    data:{prompt:"context".repeat(300), text:"N"}}]});
  assert.equal(one("token").textContent, "N");
  assert.equal(one("data").textContent, "N");
  one("jump").onclick();
  assert.deepEqual(jumps, [1]);
});
