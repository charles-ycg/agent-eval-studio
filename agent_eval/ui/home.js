"use strict";

function selectLibrary(section) {
  const tabs=document.querySelectorAll("[data-library]");
  if (![...tabs].some(tab=>tab.dataset.library===section)) section="custom";
  for (const tab of tabs) tab.setAttribute("aria-pressed",String(tab.dataset.library===section));
  $("customTools").hidden=$("sets").hidden=section!=="custom";
  $("badCases").hidden=section!=="bad";
  $("catalogBody").hidden=section==="custom" || section==="bad";
  return section;
}

function inspect({filter="all",id,check}={}) {
  navigate("report");
  $("search").value=$("group").value="";
  $("filter").value=filter;
  if (id) {
    selected=id;
    active=check??null;
  }
  showMode("inspect");
  if (id) revealCase();
}
function currentTitle() {
  return [sourceName,experiment.variants[variantIndex].name].filter(Boolean).join(" · ");
}

function overview() {
  const host=$("overview"), s=report.summary, current=experiment.reports[variantIndex];
  const items=[
    ["all",t("用例","Cases"),s.total],
    ["pass",labels.pass,s.pass],
    ["fail",ordinaryFailure,s.fail],
    ["critical",labels.critical,s.critical],
    ["unknown",labels.unknown,s.unknown]
  ];
  if (s.baseline_pass!=null) items.push(["regressed",labels.regressed,s.regressed],["fixed",labels.fixed,s.fixed]);
  const counts=node("div","panel headline");
  for (const [key,label,value] of items) {
    const cell=button(node("span","",label),()=>inspect({filter:key}));
    cell.append(node("b",key==="pass" || key==="fixed"?"good":["critical","regressed","fail"].includes(key)&&value?"bad":"",String(value)));
    counts.append(cell);
  }
  const variants=node("div","panel totals",node("div","line",node("h2","",t("各组通过率","Pass rate by variant")),
    button(t("对比实验","Experiments"),()=>navigate("report"))));
  for (const [i,variant] of experiment.variants.entries()) {
    const {pass,total}=variant.summary;
    const rate=node("progress");
    rate.value=pass;
    rate.max=total;
    rate.setAttribute("aria-label",variant.name);
    const name=node("div","",node("b","",variant.name),node("small","",variant.model || ""));
    if (i===variantIndex) name.firstChild.append(tag("base",t("当前","Current")));
    else if (i===referenceIndex) name.firstChild.append(tag("base",t("对照","Reference")));
    variants.append(node("div","variant-rate",name,rate,node("b","",pass+"/"+total+" · "+(100*pass/total).toFixed(1)+"%")));
  }
  const resources=node("div","panel totals",node("h2","",t("当前组用量","Current usage")));
  for (const [key,field,label] of usageColumns) {
    const stat=current.breakdown?.usage?.[key];
    if (!stat) continue;
    const value=numericText(stat[field]);
    const count=node("b","",Number.isSafeInteger(value)?value.toLocaleString("en-US"):String(value));
    if (stat.n!==s.total) count.append(node("small","",t("有记录 ","Recorded ")+stat.n+"/"+s.total));
    resources.append(node("div","line stat",label,count));
  }
  if (resources.children.length===1) resources.append(node("p","dim",t("这组记录没有用量数据。","No usage reported.")));
  const review=node("div","panel totals",node("div","line",node("h2","",t("优先排查","Triage")),
    button(t("查看未通过的用例","View cases that didn’t pass"),()=>navigate("datasets","bad"))));
  const first=report.rows.filter(r=>r.candidate.status!=="pass").sort((a,b)=>priority(a)-priority(b)).slice(0,5);
  for (const row of first) {
    const link=button(node("code","",row.id),()=>inspect({id:row.id}),"triage");
    link.append(node("span","",row.title),tag(row.candidate.status));
    review.append(link);
  }
  if (!first.length) review.append(node("p","dim",t("本组全部通过。","All cases passed.")));
  host.replaceChildren(node("div","intro",node("div","",node("h1","",currentTitle()),
    node("small","",t("点数字查看对应的用例","Select a count to see the matching cases"))),
    actions(button(t("任务历史","Run history"),()=>navigate("tasks")),button(t("开始评测","Start evaluation"),()=>navigate("evaluations"),"primary"))),
    counts,node("div","boards",variants,resources),review);
}

function evaluations() {
  const launch=node("div","launch");
  for (const [id,title,detail,label] of [
    ["modelsLink",t("基模评测","Model evaluation"),
      t("用同一组题比较模型，区分答错、格式错误和请求失败。","Compare answers on the same questions. Separate wrong answers, format errors and failed requests."),
      t("打开基模评测","Open Models")],
    ["tools",t("单智能体评测","Agent evaluation"),
      t("检查工具参数是否正确、调用顺序是否合理，有没有越权操作。","Check tool arguments, call order and permissions in a Chinese example."),
      t("回放工具调用","Replay tool calls")],
    ["team",t("多智能体评测","Multi-agent evaluation"),
      t("用同一组题比较单个智能体和团队，看看串行、并行协作各答对了哪些题。","See which questions a single agent, a serial team and a parallel team each got right."),
      t("对比团队","Compare teams")],
    ["file",t("生产评测","Production evaluation"),
      t("先去掉敏感信息，再回看线上任务。勾选没通过的用例，单独保存。","Redact production traces before import. Replay them offline and save selected cases separately."),
      t("导入已脱敏的记录","Import redacted traces")]
  ]) {
    const text=node("p","",detail);
    if (id==="tools") text.append(" ",button(t("查看单个 Agent 的回答","Qwen3 answers"),()=>$("single").click(),"link"));
    if (id==="file") text.append(" ",button(t("查看模拟示例","Try a simulated trace"),()=>$("handoff").click(),"link"));
    launch.append(node("div","panel choice",node("h2","",title),text,button(label,()=>$(id).click())));
  }
  const checks=node("div","panel totals",node("div","line",node("h2","",t("当前检查项","Current checks")),
    button(t("模拟预约重试","Simulate a booking retry"),()=>$("retry").click())));
  const counts=new Map();
  for (const row of report?.rows || []) row.candidate.checks.forEach((check,index)=>{
    const key=check.kind;
    if (!counts.has(key)) counts.set(key,{total:0,pass:0,unknown:0,fail:0,jump:{id:row.id,check:index}});
    const stat=counts.get(key);
    if ((check.status==="fail" && !stat.fail) || (check.status==="unknown" && !stat.unknown && !stat.fail))
      stat.jump={id:row.id,check:index};
    stat.total++;
    stat[check.status]++;
  });
  if (report) checks.append(node("p","dim",currentTitle()+t(" · 点一行查看对应的用例。次数包含可选检查。"," · Select a row to see a matching case. Counts include optional checks.")));
  else checks.append(button(t("载入最近实验或示例","Load latest run or demo"),()=>navigate("report")));
  for (const [kind,stat] of counts) {
    const row=button(node("code","",kind),()=>inspect(stat.jump),"triage");
    row.append(node("span","",labels.pass+" "+stat.pass+"/"+stat.total+" · "+labels.fail+" "+stat.fail+" · "+labels.unknown+" "+stat.unknown),
      node("small","",t("查看证据 →","Evidence →")));
    checks.append(row);
  }
  $("evaluations").replaceChildren(node("div","intro",node("h1","",t("选择评测对象","Choose an evaluation")),
    actions(button(t("用已有数据集发起任务","Run a saved dataset"),()=>navigate("datasets"),"primary"))),
    launch,checks);
}

function badCases() {
  const container=$("badCases");
  const rows=report.rows.filter(row=>row.candidate.status!=="pass").sort((a,b)=>priority(a)-priority(b));
  const heading=node("h2","",currentTitle());
  const table=node("div","panel totals");
  container.replaceChildren(table);
  if (!rows.length) {
    table.append(heading,node("p","dim",t("这组用例全部通过。","All cases passed in this variant.")));
    return;
  }
  const keys=new Set(rows.map(row=>row.id));
  const boxes=[];
  const toggle=button("",()=>{
    const all=keys.size===rows.length;
    boxes.forEach((box,i)=>{box.checked=!all; if (all) keys.delete(rows[i].id); else keys.add(rows[i].id);});
    refresh();
  });
  const save=button("",()=>{
    const ids=[...keys], input=dataset;
    action(t("单独保存勾选的用例","Save selected cases"),t("保存勾选用例在各组的测试记录。同名保存会新增版本。",
      "Keep the checked cases from every variant. Reusing a name adds a version."),
      t("数据集名称","Dataset name"),t("未通过的用例 · ","Selected cases · ")+currentTitle(),t("保存","Save"),async name=>{
        const body='{"name":'+JSON.stringify(name)+',"case_ids":'+JSON.stringify(ids)+',"data":'+input+'}';
        await api("/api/datasets",body);
        return "datasets";
      });
  },"primary");
  function refresh() {
    toggle.textContent=keys.size===rows.length?t("取消全选","Clear selection"):t("全选","Select all");
    save.disabled=!keys.size;
    save.textContent=t("保存为数据集","Save as dataset")+" ("+keys.size+")";
  }
  refresh();
  table.append(node("div","line",heading,dataset?actions(toggle,save):actions(button(t("导入测试记录","Import raw traces"),()=>$("upload").click()))));
  table.append(node("p","dim",dataset?t("默认全选，包含证据不足的用例。要单独保存几条，先点「取消全选」，再勾选用例，点「保存为数据集」。",
    "All cases start checked, including those with missing evidence. Choose Clear selection, check the cases you want, then choose Save as dataset."):
    t("报告只能查看。要单独保存用例，点「导入测试记录」，选择带检查规则的原文件。","This report is read-only. To save individual cases, choose Import raw traces and select the original records with their checks.")));
  for (const row of rows) {
    const box=node("input");
    box.type="checkbox";
    box.checked=true;
    box.setAttribute("aria-label",row.id);
    box.onchange=()=>{if (box.checked) keys.add(row.id); else keys.delete(row.id); refresh();};
    boxes.push(box);
    const entry=node("div","failure-row");
    if (dataset) entry.append(box);
    const target=button(node("code","",row.id),()=>inspect({id:row.id}),"triage");
    target.append(node("span","",row.title));
    if (row.change==="regressed") target.append(tag("regressed"));
    target.append(tag(row.candidate.status));
    entry.append(target);
    table.append(entry);
  }
}
