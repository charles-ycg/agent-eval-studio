const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {runInNewContext} = require("node:vm");

const script = readFileSync(require.resolve("../agent_eval/ui/annotation.js"), "utf8");

function review(english = true) {
  const files = {}, listeners = {};
  const window = {
    confirm: () => false,
    addEventListener(key, value) { listeners[key] = value; },
    removeEventListener(key) { delete listeners[key]; }
  };
  function node(tag, cls, ...children) {
    return {
      tag, children, options: [],
      focus() { this.focused = true; },
      add(option) { this.options.push(option); },
      append(...items) { this.children.push(...items); },
      prepend(...items) { this.children.unshift(...items); },
      replaceChildren(...items) { this.children = items; },
      setAttribute(key, value) { this[key] = value; },
      get textContent() { return this.children.map(item => item.textContent ?? item).join(" "); },
      set textContent(value) { this.children = [value]; },
      set innerHTML(_) { assert.fail("untrusted HTML"); }
    };
  }
  const root = node("section");
  const all = (item = root) => [item, ...item.children.filter(c => c.tag).flatMap(child => all(child))];
  const find = name => all().find(el => el.tag === name || (el.tag === "button" && el.textContent === name));
  const click = text => {
    const btn = find(text);
    assert.ok(btn && !btn.disabled, text);
    btn.onclick();
  };
  runInNewContext(script, {
    window, node, $: () => root, t: (zh, en) => english ? en : zh,
    Option: class { constructor(text) { this.text = text; } },
    button: (title, onclick) => Object.assign(node("button", "", title), {onclick}),
    actions: (...items) => node("div", "", ...items),
    eventText: event => event.data?.text || "",
    download: (body, name) => { files[name] = JSON.parse(body); },
    navigate: page => { window.page = page; }
  });
  return {...window.StudioAnnotation, root, find, click, files, window, listeners};
}

const sample = {rows: [
  {id: "A", title: "leaked title", change: "regressed", baseline: {status: "critical"},
    candidate: {status: "critical", complete: true, score: 91, checks: [{reason: "leaked verdict"}], events: [
      {type: "user", data: {text: "<img onerror=alert()>"}}, {type: "answer", data: {text: "first reply"}},
      {type: "user", data: {text: "follow-up"}}, {type: "answer", data: {text: ""}},
      {type: "audit", data: {duplicate: true}}
    ]}},
  {id: "B", candidate: {status: "unknown", complete: false, events: []}},
  {id: "__proto__", candidate: {status: "pass", complete: true, events: [{type: "answer", data: {text: "done"}}]}}
]};

test("blind review keeps every turn, missing evidence and raw events separate from verdicts", () => {
  const {open, root, find, click} = review();
  open(sample, "Run");
  assert.match(root.textContent, /<img onerror=alert\(\)>.*first reply.*follow-up.*No text recorded/);
  assert.doesNotMatch(root.textContent, /leaked|regressed|critical|91|"duplicate"/);
  const trace = find("details");
  trace.open = true;
  trace.ontoggle();
  assert.match(root.textContent, /#5[\s\S]*"duplicate": true/);
  assert.doesNotMatch(root.textContent, /leaked|regressed|critical|91/);
  click("Next");
  assert.match(root.textContent, /No input recorded.*No reply recorded.*Incomplete trace/);
});

test("export waits for every ID, keeps explicit unknown and excludes notes and traces", () => {
  const {open, find, click, files, listeners} = review();
  const original = structuredClone(sample);
  open(sample, "Run", "B");
  assert.equal(find("select").selectedIndex, 1);
  assert.ok(find("Export human labels").disabled && find("Export auto labels").disabled);
  click("Insufficient evidence");
  find("textarea").value = "missing receipt";
  find("textarea").oninput();
  click("Export draft with notes");
  assert.deepEqual(files["review-draft.json"].slice(0, 2), [
    {id: "A", status: null, reason: ""}, {id: "B", status: "unknown", reason: "missing receipt"}
  ]);
  assert.ok(find("Export human labels").disabled);
  click("Next unreviewed");
  click("Pass");
  click("Next unreviewed");
  click("Fail");
  assert.ok(find("Next unreviewed").disabled);
  click("Clear decision");
  assert.ok(find("Export human labels").disabled);
  click("Fail");
  click("Export auto labels");
  assert.ok(listeners.beforeunload);
  click("Export human labels");
  assert.equal(listeners.beforeunload, undefined);
  const expected = [{id: "A", status: "fail"}, {id: "B", status: "unknown"}, {id: "__proto__", status: "pass"}];
  assert.deepEqual(files["human-labels.json"], expected);
  assert.deepEqual(files["auto-labels.json"], [{id: "A", status: "critical"}, ...expected.slice(1)]);
  assert.deepEqual(sample, original);
});

test("identical IDs and names in different reports never share work or silently discard a draft", () => {
  const {open, find, click, confirmReplace, window, listeners} = review();
  open(sample, "Same");
  click("Next");
  click("Fail");
  find("textarea").value = "private";
  find("textarea").oninput();
  open(structuredClone(sample), "Same", "B");
  assert.equal(find("Fail")["aria-pressed"], "false");
  assert.equal(find("textarea").value, "");
  assert.ok(listeners.beforeunload);
  assert.equal(confirmReplace(), false);
  open(sample, "Same", "A");
  assert.equal(find("select").selectedIndex, 1);
  assert.equal(find("Fail")["aria-pressed"], "true");
  assert.equal(find("textarea").value, "private");
  window.confirm = () => true;
  assert.equal(confirmReplace(), true);
  assert.equal(listeners.beforeunload, undefined);
  open(sample, "Same", "B");
  assert.equal(find("textarea").value, "");
});

test("exporting labels leaves unexported notes and other variants protected", () => {
  const {open, find, click, confirmReplace, listeners} = review();
  const a = {rows: [sample.rows[0]]}, b = structuredClone(a);
  open(a, "A");
  click("Pass");
  open(b, "B");
  find("textarea").value = "held separately";
  find("textarea").oninput();
  click("Fail");
  click("Export human labels");
  assert.equal(confirmReplace(), false);
  click("Export draft with notes");
  assert.equal(confirmReplace(), false);
  open(a, "A");
  click("Export human labels");
  assert.equal(listeners.beforeunload, undefined);
  assert.equal(confirmReplace(), true);
});

test("empty and malformed reports offer a way back and never produce misaligned labels", () => {
  const {open, root, find, click, window} = review(false);
  open(null);
  assert.match(root.textContent, /请先打开/);
  click("前往实验对比");
  assert.equal(window.page, "report");
  const [a] = sample.rows;
  for (const rows of [[a,a], [{...a, id: " A"}], [{...a, id: "A\u0085"}], [{...a, id: ""}], [{id:"A"}],
    [{...a, candidate: {...a.candidate, complete:false, status:"pass"}}]]) {
    open({rows});
    assert.match(root.textContent, /用例编号/);
    assert.equal(find("导出人工标签"), undefined);
  }
});
