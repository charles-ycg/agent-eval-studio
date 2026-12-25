"use strict";

function renderReplay(run, onJump, english) {
  const {events, checks = []} = run;
  const lineage = run.lineage || {};
  const total = events.length;
  const t = (zh, en) => english ? en : zh;
  function el(tag, cls, ...parts) {
    const item = document.createElement(tag);
    item.className = "replay-" + cls;
    item.append(...parts);
    return item;
  }
  function button(cls, action, ...parts) {
    const item = el("button", cls, ...parts);
    item.type = "button";
    item.onclick = action;
    return item;
  }
  const heading = t("协作回放", "Collaboration replay");
  const head = el("div", "head", el("h3", "title", heading));
  const root = el("section", "panel", head);
  root.setAttribute("aria-label", heading);
  if (run.complete === false) head.append(el("small", "gap", t("采集未完成", "Incomplete trace")));
  if (!total) {
    root.append(el("p", "empty", t("没有记录到事件", "No events recorded")));
    return root;
  }

  const kinds = {
    call: t("调用关联", "Call link"), parent: t("父事件", "Parent"),
    propagation: t("错误传播记录", "Recorded propagation"), recovery: t("恢复记录", "Recorded recovery")
  };
  const valid = id => Number.isInteger(id) && id > 0 && id <= total;
  // Use only recorded links. Event order determines position, never a dependency.
  const links = new Map();
  let count = 0;
  for (const edge of lineage.edges || []) {
    const {source, target, kind} = edge;
    if (!valid(source) || !valid(target) || source >= target || !Object.hasOwn(kinds, kind)) continue;
    for (const id of [source, target]) {
      if (!links.has(id)) links.set(id, []);
      links.get(id).push(edge);
    }
    count++;
  }
  head.append(el("small", "count", count ? t(count+" 条关联", count+(count === 1 ? " link" : " links"))
    : t("没有记录到关联", "No recorded links")));

  const failed = new Set((lineage.failure_evidence || []).filter(valid));
  const unknown = new Set();
  for (const check of checks) {
    const refs = check.status === "fail" ? failed : check.status === "unknown" ? unknown : null;
    if (refs) for (const id of check.evidence || []) if (valid(id)) refs.add(id);
  }
  const reasons = {
    missing_call_id: t("缺少调用编号", "Missing call ID"),
    invalid_call_id: t("调用编号格式无效", "Invalid call ID"),
    unpaired_call: t("调用或回执未配对", "Unpaired call or receipt"),
    duplicate_call_id: t("调用编号重复", "Duplicate call ID"),
    cross_turn: t("调用跨轮次", "Call spans turns"),
    name_mismatch: t("调用名称不一致", "Call names differ"),
    invalid_pair: t("事件顺序或类型不符", "Incompatible order or event types"),
    invalid_parents: t("前序事件引用无效", "Invalid parent reference"),
    invalid_propagation: t("错误传播证据不足", "Insufficient propagation evidence"),
    invalid_recovery: t("恢复证据不足", "Insufficient recovery evidence")
  };
  const issues = new Map();
  for (const {event, code} of lineage.issues || []) {
    if (!valid(event)) continue;
    if (!issues.has(event)) issues.set(event, []);
    issues.get(event).push(Object.hasOwn(reasons, code) ? reasons[code] : code);
  }
  const flags = [
    [failed, "fail", "×", t("失败检查引用", "Cited by failed check")],
    [new Set((lineage.errors || []).filter(valid)), "error", "!", t("错误记录", "Recorded error")],
    [issues, "issue", "!", t("关联不明", "Unresolved link")],
    [unknown, "unknown", "?", t("证据不足", "Inconclusive check")]
  ].filter(([ids]) => ids.size);
  const actor = id => events[id-1].agent || t("未标注", "No agent");
  const marks = id => flags.filter(([ids]) => ids.has(id));
  const legend = el("div", "legend");
  for (const [ids, cls, symbol, label] of flags) {
    const unit = t(" 个事件", ids.size === 1 ? " event" : " events");
    legend.append(el("span", cls, symbol+" "+label+" · "+ids.size+unit));
  }
  if (checks.some(c => c.status === "fail" && !c.evidence?.length))
    legend.append(el("span", "fail", t("有失败检查未引用事件", "Failed check without a cited event")));
  if (checks.some(c => c.status === "unknown" && !c.evidence?.length))
    legend.append(el("span", "unknown", t("有检查证据不足且无引用事件", "Inconclusive check without a cited event")));

  const range = el("input", "range");
  range.type = "range";
  range.min = 1;
  range.max = total;
  range.step = 1;
  range.disabled = total === 1;
  range.setAttribute("aria-label", t("事件序号", "Event number"));
  range.title = t("← → 逐步查看，Home / End 查看首尾", "← → Step through events. Home / End for first and last.");
  const position = el("span", "position");
  const prev = button("step", () => show(current-1), "‹");
  const next = button("step", () => show(current+1), "›");
  prev.setAttribute("aria-label", t("上一个事件", "Previous event"));
  next.setAttribute("aria-label", t("下一个事件", "Next event"));
  head.append(el("div", "controls", prev, range, position, next));
  const roles = el("div", "roles");
  const plot = el("div", "plot");
  const chart = el("div", "chart", roles, plot);
  const summary = el("div", "summary");
  summary.setAttribute("aria-live", "polite");
  const jump = button("jump", () => onJump(current));
  const data = el("code", "data");
  const related = el("div", "links");
  root.append(chart, legend, el("div", "readout", el("div", "info", summary, jump), data, related));

  const firstMarked = flags.length ? flags[0][0].keys().next().value : 1;
  let current = valid(lineage.first_failure) ? lineage.first_failure : firstMarked;
  let capacity = 7, start = 0;
  function draw(focus) {
    const size = Math.min(capacity, total);
    if (!start || current < start || current >= start + size)
      start = Math.max(1, Math.min(total-size+1, current-Math.floor(size/2)));
    const end = start + size;
    const rows = new Map();
    roles.replaceChildren(el("span", "axis", t("事件序号", "Event no.")));
    for (let id = start; id < end; id++) {
      const key = events[id-1].agent;
      if (rows.has(key)) continue;
      rows.set(key, rows.size);
      const lane = el("span", key === events[current-1].agent ? "active" : "lane", actor(id));
      lane.title = actor(id);
      roles.append(lane);
    }
    const row = id => rows.get(events[id-1].agent);
    const svg = tag => document.createElementNS("http://www.w3.org/2000/svg", tag);
    const lines = svg("svg");
    lines.setAttribute("viewBox", "0 0 "+size*100+" "+rows.size*32);
    lines.setAttribute("preserveAspectRatio", "none");
    lines.setAttribute("aria-hidden", "true");
    plot.style.setProperty("--steps", size);
    plot.replaceChildren(lines);
    for (let id = start; id < end; id++) {
      for (const {source, target} of links.get(id) || []) {
        if (source !== id || target >= end) continue;
        const x = (source-start)*100+50, y = row(source)*32+16;
        const u = (target-start)*100+50, v = row(target)*32+16;
        const mid = (x+u)/2, bend = y === v ? 16 : 0;
        const path = svg("path");
        // Route long links between lanes, clear of intermediate events.
        const gap = v + (y > v ? 14 : -14);
        const curve = target-source === 1 || target-source === 2 && Math.abs(y-v) <= 32
          ? `C${mid} ${y-bend} ${mid} ${v-bend} ${u} ${v}`
          : `C${x+50} ${y} ${x+50} ${gap} ${x+84} ${gap} H${u-84} C${u-50} ${gap} ${u-50} ${v} ${u} ${v}`;
        path.setAttribute("d", `M${x} ${y} ${curve}`);
        if (source === current || target === current) path.setAttribute("class", "replay-selected");
        lines.append(path);
      }
      const event = events[id-1], statuses = marks(id);
      const [, cls, symbol] = statuses[0] || [null, "normal", ""];
      const dot = el("span", "dot replay-"+cls, symbol);
      dot.style.setProperty("--row", row(id));
      const step = button("event", () => show(id, true), el("span", "number", String(id)), dot);
      const value = event.data?.text;
      if (typeof value === "string" && /^[A-Za-z0-9]{1,2}$/.test(value)) {
        const mark = el("span", "token", value);
        mark.style.setProperty("--row", row(id));
        step.append(mark);
      }
      step.title = ["#"+id, actor(id), event.type, event.name, ...statuses.map(s => s[3])].join(" · ");
      step.setAttribute("aria-label", step.title);
      step.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight Home End");
      step.tabIndex = id === current ? 0 : -1;
      if (id === current) step.setAttribute("aria-current", "step");
      plot.append(step);
      if (focus && id === current) step.focus({preventScroll:true});
    }
  }

  function connections(offset = 0) {
    const edges = links.get(current) || [];
    related.replaceChildren();
    for (const {source, target, kind} of edges.slice(offset, offset+3)) {
      const other = current === source ? target : source;
      const direction = other === source ? t("来自 ", "From ") : t("至 ", "To ");
      const label = kinds[kind]+" · #"+source+" → #"+target+" · "+direction+actor(other);
      related.append(button("relation", () => show(other, true), label));
    }
    if (edges.length > 3) {
      const more = button("more", () => {
        connections(offset+3 < edges.length ? offset+3 : 0);
        related.lastChild.focus();
      }, t("切换关联 ", "More links ")+(1+offset/3)+"/"+Math.ceil(edges.length/3));
      related.append(more);
    }
  }

  function show(id, focus = false) {
    if (!valid(id)) return;
    const atLimit = (id === 1 && document.activeElement === prev) || (id === total && document.activeElement === next);
    current = id;
    range.value = id;
    position.textContent = id+" / "+total;
    prev.disabled = id === 1;
    next.disabled = id === total;
    const event = events[id-1];
    const meta = [actor(id), event.type, event.name];
    if (event.turn != null) meta.push(t("第 "+JSON.stringify(event.turn)+" 轮", "Turn "+JSON.stringify(event.turn)));
    summary.replaceChildren(el("strong", "identity", meta.join(" · ")));
    for (const [, cls, symbol, label] of marks(id)) summary.append(el("span", cls, symbol+" "+label));
    if (issues.has(id)) summary.append(el("span", "reason", issues.get(id).join(" · ")));
    jump.textContent = t("原始事件 #", "View event #")+id+" →";
    const text = event.data?.text;
    const raw = typeof text === "string" && text.trim() ? text : event.data ? JSON.stringify(event.data) : "";
    data.textContent = raw.length > 300 ? raw.match(/^.{0,300}/su)[0]+"…" : raw;
    connections();
    draw(focus || atLimit);
  }
  root.onkeydown = e => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const keys = {ArrowLeft: current-1, ArrowRight: current+1, Home: 1, End: total};
    if (!Object.hasOwn(keys, e.key)) return;
    e.preventDefault();
    show(keys[e.key], e.target !== range);
  };
  range.oninput = () => show(Number(range.value));
  show(current);
  if (typeof ResizeObserver === "function") {
    new ResizeObserver(([entry]) => {
      const width = entry.contentRect.width;
      const limit = Math.min(14, Math.max(1, Math.floor(width / Math.max(26, String(total).length*8+8))));
      if (!width || limit === capacity) return;
      capacity = limit;
      start = 0;
      draw(plot.contains(document.activeElement));
    }).observe(plot);
  }
  return root;
}
