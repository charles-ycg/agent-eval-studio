"use strict";

(() => {
  // A comparison can change the baseline without changing the original candidate report.
  let drafts = new WeakMap();
  const pending = new Set();
  const choices = {
    pass: t("通过", "Pass"),
    fail: t("失败", "Fail"),
    unknown: t("证据不足", "Insufficient evidence")
  };
  const unmarked = t("未标注", "Unreviewed");

  function warn(event) {
    event.preventDefault();
    event.returnValue = true;
  }

  function guard(draft) {
    if (draft.labelsChanged || draft.notesChanged) pending.add(draft);
    else pending.delete(draft);
    if (pending.size) window.addEventListener("beforeunload", warn);
    else window.removeEventListener("beforeunload", warn);
  }

  function confirmReplace() {
    if (pending.size && !window.confirm(t(
      "仍有人工标注或理由未导出。载入新实验会清除所有配置的标注，继续吗？",
      "Some labels or notes have not been exported. Load a new experiment and discard all review drafts?"))) return false;
    pending.clear();
    window.removeEventListener("beforeunload", warn);
    drafts = new WeakMap();
    $("annotation").replaceChildren();
    return true;
  }

  function valid(rows) {
    const seen = new Set();
    // Match Python str.strip() in examples/agreement.py, including control separators.
    const padded = /^[\p{White_Space}\x1c-\x1f]|[\p{White_Space}\x1c-\x1f]$/u;
    return rows.every(row => {
      const {id, candidate} = row || {};
      if (typeof id !== "string" || !id || padded.test(id) || seen.has(id)) return false;
      seen.add(id);
      return Array.isArray(candidate?.events) && typeof candidate.complete === "boolean" &&
        (candidate.status === "critical" || candidate.status === "unknown" ||
          (candidate.complete && ["pass", "fail"].includes(candidate.status)));
    });
  }

  function evidence(body, {events, complete}) {
    body.replaceChildren();
    body.scrollTop = 0;
    const seen = new Set();
    for (const [i, event] of events.entries()) {
      if (event?.type !== "user" && event?.type !== "answer") continue;
      seen.add(event.type);
      const role = event.type === "user" ? t("输入", "Input") : t("答复", "Reply");
      const text = eventText(event);
      body.append(node("article", "", node("h3", "", role, node("small", "", " #"+(i+1))),
        node("p", text ? "" : "dim", text || t("没有文本", "No text recorded"))));
    }
    if (!seen.has("user")) body.prepend(node("p", "dim", t("未记录输入", "No input recorded")));
    if (!seen.has("answer")) body.append(node("p", "dim", t("未记录答复", "No reply recorded")));
    if (!complete) body.append(node("small", "", t("采集未完成", "Incomplete trace")));
    if (events.length) {
      const trace = node("details", "", node("summary", "", t("原始事件", "Raw events")+" · "+events.length));
      trace.ontoggle = () => {
        if (!trace.open) return;
        trace.ontoggle = null;
        events.forEach((event, i) => trace.append(node("pre", "", "#"+(i+1)+"  "+JSON.stringify(event, null, 2))));
      };
      body.append(trace);
    }
  }

  function open(report, label, selectedId) {
    const section = $("annotation");
    const intro = node("div", "intro", node("h1", "", t("人工标注", "Human review")));
    section.replaceChildren(intro);
    const rows = report?.rows;
    const empty = !Array.isArray(rows) || !rows.length;
    if (empty || !valid(rows)) {
      section.append(node("div", "panel blank", node("h3", "", empty ?
        t("请先打开一份评测报告", "Open a report to start reviewing") :
        t("请检查用例编号和配置结果是否完整且唯一", "Check case IDs and variant results for missing or duplicate entries")),
        button(t("前往实验对比", "Open experiments"), () => navigate("report"))));
      return;
    }
    if (!drafts.has(report)) drafts.set(report, {
      index: Math.max(0, rows.findIndex(row => row.id === selectedId)),
      marks: rows.map(() => ({status: null, reason: ""}))
    });
    const draft = drafts.get(report);
    const {marks} = draft;
    const progress = node("span");
    progress.setAttribute("role", "status");
    const picker = node("select");
    picker.setAttribute("aria-label", t("标注用例", "Review case"));
    const optionText = i => (i+1)+" · "+rows[i].id+" · "+(choices[marks[i].status] || unmarked);
    rows.forEach((row, i) => picker.add(new Option(optionText(i), i)));
    picker.onchange = () => show(picker.selectedIndex);
    const conversation = node("div", "annotation-evidence");
    conversation.tabIndex = 0;
    conversation.setAttribute("role", "region");
    conversation.setAttribute("aria-label", t("对话和事件", "Conversation and events"));
    const previous = button(t("上一条", "Previous"), () => show(draft.index-1));
    const next = button(t("下一条", "Next"), () => show(draft.index+1));
    const remaining = button(t("下一条未标注", "Next unreviewed"), () => {
      let i = draft.index;
      do { i = (i+1) % rows.length; } while (i !== draft.index && marks[i].status);
      show(i);
    }, "primary");
    const human = button(t("导出人工标签", "Export human labels"), () => save("human"), "primary");
    const automatic = button(t("导出自动标签", "Export auto labels"), () => save("auto"));
    const notes = button(t("另存含理由的草稿", "Export draft with notes"), () => save("draft"));
    const summary = node("small");
    const verdict = node("div", "annotation-verdict");
    const controls = node("div", "annotation-choices");
    controls.setAttribute("role", "group");
    controls.setAttribute("aria-label", t("人工判断", "Your decision"));
    const reason = node("textarea");
    reason.spellcheck = false;
    reason.autocomplete = "off";
    reason.oninput = () => {
      marks[draft.index].reason = reason.value;
      draft.notesChanged = true;
      guard(draft);
    };
    const reset = button(t("撤销判断", "Clear decision"), () => mark(null));
    for (const [status, title] of Object.entries(choices)) {
      const choice = button(title, () => mark(status));
      choice.value = status;
      controls.append(choice);
    }
    verdict.append(node("div", "line", node("h2", "", t("本条判断", "Your decision")), reset),
      controls, node("label", "", t("理由（选填）", "Reason (optional)"), reason),
      actions(previous, next, remaining));
    intro.append(actions(notes, automatic, human));
    section.append(node("div", "panel",
      node("div", "record", node("div", "", node("strong", "", label || t("当前配置", "Current variant")),
        node("div", "dim", t("已隐藏自动判定", "Automatic verdicts hidden"))), picker, progress),
      node("div", "annotation-body", conversation, verdict),
      node("div", "record", summary, node("small", "", t("草稿仅留在本页，刷新前请导出。",
        "Drafts live only on this page. Export before reloading.")))));

    function save(kind) {
      if (kind !== "draft" && marks.some(mark => !mark.status)) return;
      const data = rows.map(({id, candidate}, i) => kind === "draft" ? {id, ...marks[i]} :
        {id, status: kind === "auto" ? candidate.status : marks[i].status});
      download(JSON.stringify(data, null, 2), kind === "draft" ? "review-draft.json" : kind+"-labels.json");
      if (kind !== "auto") draft.labelsChanged = false;
      if (kind === "draft") draft.notesChanged = false;
      guard(draft);
    }

    function mark(status) {
      if (marks[draft.index].status === status) return;
      marks[draft.index].status = status;
      draft.labelsChanged = true;
      guard(draft);
      picker.options[draft.index].text = optionText(draft.index);
      sync();
    }

    function sync() {
      const current = marks[draft.index].status;
      for (const btn of controls.children) btn.setAttribute("aria-pressed", String(btn.value === current));
      reset.disabled = !current;
      const reviewed = marks.filter(mark => mark.status).length;
      const unknown = marks.filter(mark => mark.status === "unknown").length;
      progress.textContent = t("已标注 ", "Reviewed ")+reviewed+" / "+rows.length+" · "+choices.unknown+" "+unknown;
      human.disabled = automatic.disabled = reviewed < rows.length;
      remaining.disabled = reviewed + (current ? 0 : 1) === rows.length;
      summary.textContent = human.disabled ?
        t("全部标注后可导出两份标签。", "Review every case to export both label files.") :
        t("已全部标注，可导出两份标签进行一致性分析。", "Review complete. Export both label files to compare agreement.");
    }

    function show(i, focus = true) {
      draft.index = picker.selectedIndex = i;
      previous.disabled = i === 0;
      next.disabled = i === rows.length-1;
      reason.value = marks[i].reason;
      evidence(conversation, rows[i].candidate);
      sync();
      if (focus) conversation.focus();
    }
    show(draft.index, false);
  }

  window.StudioAnnotation = {open, confirmReplace};
})();
