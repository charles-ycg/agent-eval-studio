"use strict";
const params=new URLSearchParams(location.search);
const english=params.get("lang")==="en";
const $ = id => document.getElementById(id);
const t = (zh,en) => english ? en : zh;
if (english) {
  // Only replace the leading label. Nested controls and tooltips must stay intact.
  for (const el of document.querySelectorAll("[data-en]")) el.firstChild.nodeValue=el.dataset.en;
  for (const attr of ["lang","aria-label","title","placeholder"]) {
    const key="data-en-"+attr;
    for (const el of document.querySelectorAll("["+key+"]")) el.setAttribute(attr,el.getAttribute(key));
  }
}
function setLanguageLink(url) {
  if (english) url.searchParams.delete("lang");
  else url.searchParams.set("lang","en");
  $("language").href=url.href;
}
setLanguageLink(new URL(location.href));

function linkLanguage(source) {
  // Only built-in examples and the CLI snapshot can be reopened from a URL.
  const url=new URL(location.href);
  url.searchParams.delete("input");
  url.searchParams.delete("example");
  if (source==="input") url.searchParams.set("input","1");
  else if (source) url.searchParams.set("example",source);
  // Keep the bare launch URL eligible to show the latest completed run.
  if (experiment || params.has("input") || params.has("example")) history.replaceState(null,"",url.href);
  setLanguageLink(url);
  $("language").onclick=source ? null : ()=>confirm(t(
    "切换语言将重新加载工作台，当前预览可能丢失。已保存的数据集和任务会保留。继续吗？",
    "Switch languages and reload? The current preview may be lost. Saved datasets and runs will stay."));
}

const labels = english ?
  {all:"All cases",blocked:"Not passed",pass:"Pass",fail:"Fail",critical:"Critical",unknown:"Unknown",
   fixed:"Fixed",regressed:"Regressed",same:"Unchanged",inconclusive:"Inconclusive",still_failing:"Still failing"} :
  {all:"全部用例",blocked:"未通过",pass:"通过",fail:"失败",critical:"严重违规",unknown:"证据不足",
   fixed:"已修复",regressed:"退化",same:"未变",inconclusive:"无法比较",still_failing:"仍失败"};
const ordinaryFailure=t("普通失败","Noncritical failures");
let dataset = "", report, selected, active, experiment, referenceIndex, variantIndex, selectedPair;
let page = "report", request = 0, timer, sourceName = "", datasetName = "";

function node(tag, cls, ...parts) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.append(...parts);
  return el;
}
function tag(key, label) {
  return node("span","tag " + key,label || labels[key]);
}
function metric(key,name,value,style="") {
  const item = node("button","metric",node("span","",name),node("b",style,String(value)));
  item.value = key;
  item.title = t("筛选"+(key==="pass"?"当前组通过的":name)+"用例","Filter cases · "+labels[key]);
  item.onclick = ()=>{
    $("filter").value=$("filter").value===key?"all":key;
    list();
  };
  return item;
}
function summary(s) {
  const paired = s.baseline_pass !== null;
  $("summary").replaceChildren(
    metric("pass",t("通过率 · ","Pass rate · ")+s.pass+"/"+s.total,(100*s.pass/s.total).toFixed(1)+"%")
  );
  if (paired) $("summary").append(
    metric("regressed",labels.regressed,s.regressed,s.regressed?"bad":""),
    metric("fixed",t("修复","Fixed"),s.fixed,s.fixed?"good":"")
  );
  $("summary").append(
    metric("fail",ordinaryFailure,s.fail,s.fail?"bad":""),
    metric("critical",labels.critical,s.critical,s.critical?"bad":""),
    metric("unknown",t("证据不足","Unknown cases"),s.unknown,s.unknown?"uncertain":"")
  );
  const group=$("group").value;
  const groups=[...new Set(report.rows.map(row=>row.group))];
  $("group").hidden=groups.length<2;
  $("group").replaceChildren(new Option(t("全部分类","All categories"),""),
    ...groups.map(name=>new Option(name,name,false,name===group && groups.length>1)));
}
function findSlice(by,name) {
  if (by==="groups") {
    const rows=report.rows.filter(row=>row.group===name);
    const row=rows.find(r=>r.candidate.status==="critical")||rows.find(r=>r.candidate.status!=="pass")||rows[0];
    return {row,index:null};
  }
  for (const test of [
    c=>c.critical && c.status==="fail",
    c=>c.status==="fail",
    c=>c.status==="unknown",
    (c,run)=>!run.complete,
    ()=>true
  ]) {
    for (const row of report.rows) {
      const index=row.candidate.checks.findIndex(c=>c.owner===name && test(c,row.candidate));
      if (index>=0) return {row,index};
    }
  }
}

function exploreSlice(by,name) {
  const {row,index}=findSlice(by,name);
  $("filter").value="all";
  $("group").value=by==="groups" && !$("group").hidden ? name : "";
  $("search").value="";
  $("slices").hidden=true;
  $("analyze").setAttribute("aria-expanded","false");
  selected=row.id;
  active=index;
  openCase(row.id);
}

function trialSummary(r) {
  if (r.reason==="inconsistent_trials")
    return t("同题的输入或验收条件不一致","Inputs or grading conditions differ across trials");
  if (r.reason) return t("试次编号或次数不齐","Missing, duplicate or uneven trials");
  return r.k+t(" 次运行 · 至少通过一次 "," trials · Passed at least once ")+r.any_pass+"/"+r.scenarios+
    t(" · 每次都通过 "," · Passed every trial ")+r.all_pass+"/"+r.scenarios;
}
function breakdown() {
  const host=$("slices");
  const {reports}=experiment;
  const current=reports[variantIndex].breakdown;
  const base=report.summary.baseline_pass==null ? null : reports[referenceIndex].breakdown;
  const help=$("sliceHelp");
  host.replaceChildren(help);
  help.hidden=true;
  if (!current) {
    host.hidden=true;
    return;
  }
  const trigger=button(t("分组分析","Breakdown"),()=>{
    host.hidden=!host.hidden;
    trigger.setAttribute("aria-expanded",String(!host.hidden));
  },"link");
  trigger.id="analyze";
  trigger.setAttribute("aria-controls","slices");
  trigger.setAttribute("aria-expanded",String(!host.hidden));
  $("summary").append(trigger);
  const ratio=item=>item.passed+"/"+item.total;
  const cols=[t("分组","Group"),...(base?[t("对照通过","Reference passed")]:[]),
    t("当前通过","Current passed"),labels.critical,t("证据覆盖","Evidence coverage")];
  const body=node("tbody");
  const short={"Reference passed":"Ref. pass","Current passed":"Now","Evidence coverage":"Covered"};
  const head=node("tr","",...cols.map(text=>{
    if (!short[text]) return node("th","",text);
    const th=node("th","",node("span","full-label",text),node("span","short-label",short[text]));
    th.setAttribute("aria-label",text);
    th.title=text;
    return th;
  }));
  help.hidden=false;
  head.firstChild.append(help);
  for (const by of ["owners","groups"]) {
    const ref=new Map(base?.[by].map(item=>[item.name,item]));
    for (const item of current[by]) {
      const label=button(item.name,()=>exploreSlice(by,item.name),"link");
      label.title=by==="groups"?t("筛选该分类的用例","Filter cases by this category"):
        t("定位该角色的检查项，优先显示异常","Jump to a check for this role, prioritizing problems");
      label.setAttribute("aria-label",item.name+" · "+label.title);
      const key=node("th","",node("small","",by==="groups"?t("分类","Category"):t("角色","Role")),label);
      key.scope="row";
      const row=node("tr","",key);
      if (base) row.append(node("td","",ratio(ref.get(item.name))));
      const passed=node("td","",ratio(item));
      if (base) {
        const delta=item.passed-ref.get(item.name).passed;
        if (delta) passed.append(node("small",delta>0?"good":"bad",(delta>0?" +":" ")+delta));
      }
      row.append(passed,node("td",item.critical?"bad":"",String(item.critical)),
        node("td","",item.covered+"/"+item.total));
      body.append(row);
    }
  }
  host.append(node("table","",node("thead","",head),body));
  const usage=current.usage||{};
  const {reliability:r}=current;
  const measured=[];
  if (r) measured.push(trialSummary(r));
  if (usage.duration_ms) {
    const {p50,p95,n}=usage.duration_ms;
    measured.push("P50 / P95 "+numericText(p50)+" / "+numericText(p95)+" ms (n="+n+")");
  }
  for (const [key,label] of [["input_tokens",t("输入 tokens","Input tokens")],["output_tokens",t("输出 tokens","Output tokens")],
      ["model_calls",t("模型调用","Model calls")],["cost_usd",t("费用 USD","Cost (USD)")]]) {
    if (usage[key]) measured.push(label+" "+numericText(usage[key].total)+" (n="+usage[key].n+")");
  }
  if (usage.cost_usd?.per_success!=null)
    measured.push(t("每次成功 USD ","Cost per success (USD) ")+numericText(usage.cost_usd.per_success));
  if (measured.length) host.append(node("div","usage",node("strong","",t("当前组","Current")),...measured.map(v=>node("span","",v))));
}

function choices(label,...keys) {
  const options=node("optgroup");
  options.label=label;
  for (const key of keys) options.append(new Option(key==="fail"?ordinaryFailure:labels[key],key));
  return options;
}
let mode = "inspect";
const modes = document.querySelectorAll("[data-mode]");

function primaryCheck(row) {
  const checks=row.candidate.checks;
  for (const matches of [
    c=>c.critical && c.status==="fail",
    c=>c.required && c.status==="fail",
    c=>c.status==="unknown",
    (c,i)=>row.baseline && c.status!==row.baseline.checks[i].status,
    c=>c.status!=="pass"
  ]) {
    const index=checks.findIndex(matches);
    if (index>=0) return index;
  }
  return 0;
}

function showMode(next) {
  mode=next;
  list();
}
function openCase(id) {
  if (selected!==id) active=null;
  selected=id;
  showMode("inspect");
  $("detail").querySelector("h2").focus({preventScroll:true});
  $("work").scrollIntoView({block:"nearest"});
}

// The engine distinguishes integer and floating point values. Keep their JSON spelling.
function parseReport(raw) {
  if (!JSON.rawJSON) return JSON.parse(raw);
  return JSON.parse(raw,(_,value,context)=>
    typeof value==="number" && context.source!==String(value) ? JSON.rawJSON(context.source) : value);
}
function numericText(value) {
  return JSON.isRawJSON?.(value) ? value.rawJSON : value;
}
function scoreText(score) {
  return score==null ? "—" : String(Number(numericText(score)));
}
function fieldAt(event,path) {
  let value=event;
  for (const key of path.split(".")) {
    if (!value || typeof value!=="object" || Array.isArray(value) ||
        JSON.isRawJSON?.(value) || !Object.hasOwn(value,key)) return;
    value=value[key];
  }
  return value;
}
function eventText(event) {
  const text=event?.data?.text;
  return typeof text==="string" && text.trim() ? text : "";
}
function question(events) {
  return eventText(events.findLast(e=>e.type==="user"));
}
function outcome(result) {
  return tag(result.status,labels[result.status]+(result.score===null?"":" · "+scoreText(result.score)+t(" 分"," pts")));
}
function turnLabel(turn) {
  return turn==null?"":t("第 "+numericText(turn)+" 轮","Turn "+numericText(turn));
}
function answer(title, result) {
  const event=result.events.findLast(e=>e.type==="answer");
  const card=node("article","answer "+result.status,
    node("div","line",node("strong","",title),outcome(result)),
    node("p","",eventText(event) || (event?t("最后一条答复没有文本","Final reply contains no text"):t("未记录答复","No reply recorded"))));
  if (event) {
    const turn=turnLabel(event.turn);
    card.append(node("small","",[event.agent,turn,t("最后一条答复","Final reply")].filter(Boolean).join(" · ")));
  }
  if (result.complete===false) card.append(tag("unknown",t("采集未完成","Incomplete trace")));
  return card;
}

// Event positions belong to one run. Related events help explain a missing match.
function references(run,rule) {
  const confirmed=rule.evidence;
  if (confirmed.length) return {label:t("证据","Evidence"),ids:confirmed.slice(0,4),total:confirmed.length};
  const ids=[];
  if (rule.status==="fail" && rule.where?.type) {
    for (const [i,event] of run.events.entries()) {
      if (event.type===rule.where.type) ids.push(i+1);
      if (ids.length===3) break;
    }
  }
  return {label:t("同类事件","Related events"),ids,total:ids.length};
}
function jumpEvent(side,index) {
  if (mode!=="trace") showMode("trace");
  const event=$("trace").children[side].querySelectorAll(".event")[index-1];
  event.focus({preventScroll:true});
  event.scrollIntoView({block:"center"});
}
function bindings(rule,events,ids,side,title) {
  const rows=new Map();
  for (const i of ids) {
    const event=events[i-1];
    const key=JSON.stringify(fieldAt(event,rule.key));
    const values=(rule.same_fields||[]).map(path=>JSON.stringify(fieldAt(event,path))??"—");
    if (!rows.has(key))
      rows.set(key,node("div","refs binding",node("code","",key??"—")));
    const group=rows.get(key);
    if (group.children.length>1) group.append(node("span","dim","→"));
    const link=button("#"+i+" "+(values.length?values.join(" · "):event.name),()=>jumpEvent(side,i));
    link.title=[event.name,rule.key+" = "+(key??"—"),
      ...values.map((v,j)=>rule.same_fields[j]+" = "+v)].join(" · ");
    link.setAttribute("aria-label",title+" · #"+i+" · "+link.title);
    group.append(link);
  }
  return node("div","bindings "+rule.status,...rows.values());
}

function evidence(title,run,side) {
  const rule=run.checks[active];
  const card=node("section","evidence",
    node("div","line",node("strong","",title),tag(rule.status)),
    node("p","",rule.reason));
  const {label,ids,total}=references(run,rule);
  if (rule.kind==="chain" && ids.length) {
    card.append(bindings(rule,run.events,ids,side,title));
    if (total>ids.length) card.append(node("small","",t("共 "+total+" 条证据",total+" evidence events")));
  } else if (ids.length) {
    const links=node("div","refs",node("small","",label));
    for (const id of ids) {
      const event=run.events[id-1];
      const link=button("#"+id+" "+event.name,()=>jumpEvent(side,id));
      link.title=title+" · "+t("查看第 "+id+" 步","View step "+id);
      link.setAttribute("aria-label",title+" · "+label+" "+link.textContent);
      links.append(link);
    }
    if (total>ids.length) links.append(node("small","",t("共 "+total+" 条",total+" total")));
    card.append(links);
    if (typeof rule.path==="string" && rule.evidence.length) {
      const values=[];
      for (const i of ids) {
        const value=fieldAt(run.events[i-1],rule.path);
        if (value!==undefined) values.push(JSON.stringify(value));
      }
      if (values.length) card.append(node("code","value",rule.path+" = "+values.join(" / ")));
    }
  }
  if (mode==="trace" && !rule.evidence.length && rule.status==="fail" && rule.where)
    card.append(node("div","unmatched",t("未匹配到预期事件 ","No matching event for "),node("code","",JSON.stringify(rule.where))));
  return card;
}

function trace(title,run) {
  const rule=run.checks[active], hits=new Set(rule.evidence);
  const track=node("section","column",node("div","line tr-head",node("h3","",title),outcome(run)));
  if (!run.events.length) track.append(node("p","empty",t("没有记录到事件","No events recorded")));
  run.events.forEach((event,i)=>{
    const meta=[turnLabel(event.turn),event.agent===event.type?"":event.agent,event.type].filter(Boolean);
    const entry=node("details","event"+(hits.has(i+1)?" "+rule.status:""),
      node("summary","",node("i","",String(i+1)),node("span","dim",node("span","event-side",title+" · "),meta.join(" / ")),
        node("strong","",event.name)));
    entry.tabIndex=-1;
    const fields=Object.entries(event.data||{}).map(([k,v])=>
      k==="text" && typeof v==="string" ? v : k+" = "+JSON.stringify(v));
    if (fields.length) entry.firstChild.append(node("span","detail",fields.join("  ·  ")));
    entry.append(node("pre","",JSON.stringify(event,null,2)));
    track.append(entry);
  });
  return track;
}
function detail(row) {
  const {candidate:c,baseline:b}=row;
  const paired=!!b;
  const runs=paired?[b,c]:[c];
  const titles=runs.map((_,i)=>experiment.variants[paired && !i?referenceIndex:variantIndex].name);
  const info=node("div","info");
  const meta=node("div","case-meta",node("code","",row.id),node("span","",row.group+" · "+row.title));
  if (paired) meta.append(tag(row.change));
  const page=node("div","pager");
  const picker=$("picker");
  for (const delta of [-1,1]) {
    const next=picker.options[picker.selectedIndex+delta];
    const go=button(delta<0?"‹":"›",()=>{
      selected=next.value;
      active=null;
      list();
      const buttons=$("detail").querySelectorAll(".pager button");
      const keep=buttons[delta===1?1:0];
      (keep.disabled?buttons[delta===1?0:1]:keep).focus({preventScroll:true});
    });
    go.disabled=!next;
    go.setAttribute("aria-label",delta<0?t("上一条","Previous case"):t("下一条","Next case"));
    page.append(go);
  }
  const title=node("h2","",question(c.events)||row.title);
  title.tabIndex=-1;
  info.append(node("div","line",meta,page),title);
  const panel=$("detail");
  panel.replaceChildren(info);
  const columns=paired?"duo":"solo";
  if (mode==="inspect")
    panel.append(node("div",columns+" answers",...runs.map((r,i)=>answer(titles[i],r))));
  if (active==null) active=primaryCheck(row);
  const check=c.checks[active];
  let heading;
  if (mode==="trace") {
    heading=node("select","rule-select");
    heading.setAttribute("aria-label",t("定位检查项","Select a check"));
    c.checks.forEach((rule,i)=>heading.add(new Option(rule.label,i,false,i===active)));
    heading.onchange=()=>{
      active=heading.selectedIndex;
      detail(row);
      $("detail").querySelector(".rule-select").focus({preventScroll:true});
    };
  } else heading=node("h3","",check.label);
  const toggle=mode==="trace"?t("返回排查","Back to case"):paired?t("查看双轨","Compare traces"):t("查看轨迹","View trace");
  const section=node("div","line section-title",heading,
    button(toggle,()=>{
      showMode(mode==="trace"?"inspect":"trace");
      $("detail").querySelector("h2").focus({preventScroll:true});
    },"link"));
  panel.append(section,node("div",columns+" inspection",...runs.map((r,i)=>evidence(titles[i],r,i))));
  if (mode==="trace") {
    const trails=node("div",columns+" trace",...runs.map((r,i)=>trace(titles[i],r)));
    trails.id="trace";
    panel.append(trails);
    return;
  }
  const count=c.checks.filter(rule=>rule.status==="pass").length;
  panel.append(node("div","line section-title",node("h3","",t("规则检查","Checks")),
    node("small","",t("当前组通过 ","Current passed ")+count+" / "+c.checks.length)));
  const checks=node("div","checks");
  c.checks.forEach((rule,i)=>{
    const label=(b?labels[b.checks[i].status]+" → ":"")+labels[rule.status];
    const btn=button(node("strong","",rule.label),()=>{
      active=i;
      detail(row);
      $("detail").querySelector(".check[aria-pressed=true]").focus({preventScroll:true});
    },"check");
    const policy=rule.critical?t("失败即拦截","Critical"):rule.required?t("必需","Required"):t("可选","Optional");
    const weight=t("权重 ","Weight ")+numericText(rule.weight);
    btn.append(node("small","",[rule.owner,policy,weight].filter(Boolean).join(" · ")),tag(rule.status,label));
    btn.setAttribute("aria-pressed",String(i===active));
    checks.append(btn);
  });
  panel.append(checks);
}


function list() {
  if (!report) return;
  const filter=$("filter").value, group=$("group").value;
  const query=$("search").value.trim().toLowerCase();
  const repeated=duplicateQuestions(report.rows);
  const rows=report.rows.filter(r=>(!group || r.group===group) &&
    (filter==="blocked" ? r.candidate.status!=="pass" :
      filter==="all" || r.change===filter || r.candidate.status===filter) &&
    (!query || [r.id,r.title,r.group,question(r.candidate.events)]
      .some(x=>x?.toLowerCase().includes(query))));
  $("count").textContent=rows.length+"/"+report.rows.length;
  for (const entry of $("summary").querySelectorAll(".metric"))
    entry.setAttribute("aria-pressed",String(entry.value===filter));
  for (const control of modes)
    control.setAttribute("aria-pressed",String(control.dataset.mode===mode));
  const picker=$("picker"),host=$("list"),grid=$("grid");
  $("work").hidden=mode==="grid";
  $("work").classList.toggle("wide",mode==="trace" || !rows.length);
  grid.hidden=mode!=="grid";
  host.hidden=mode!=="inspect" || !rows.length;
  picker.hidden=!rows.length;
  picker.replaceChildren();
  host.replaceChildren();
  grid.replaceChildren();
  $("detail").replaceChildren();
  if (!rows.length) {
    const reset=button(t("清除筛选","Clear filters"),()=>{
      $("filter").value="all";
      $("group").value=$("search").value="";
      list();
      $("search").focus();
    });
    (grid.hidden?$("detail"):grid).append(node("div","empty",t("没有符合条件的用例","No matching cases"),reset));
    return;
  }
  const row=rows.find(r=>r.id===selected) || rows[0];
  if (selected!==row.id) active=null;
  selected=row.id;
  if (mode==="grid") {
    const box=caseMatrix(rows,repeated);
    grid.append(box);
    if (box.scrollWidth>box.clientWidth) {
      const headers=box.querySelector("thead tr").cells;
      const edge=headers[variantIndex+1].getBoundingClientRect().right;
      const limit=headers[headers.length-1].getBoundingClientRect().left;
      box.scrollLeft=Math.max(0,edge-limit);
    }
    return;
  }
  for (const r of rows) {
    const state=r.candidate.status;
    const change=["regressed","fixed","inconclusive","still_failing"].includes(r.change);
    const label=labels[state]+(change?" · "+labels[r.change]:"");
    picker.add(new Option(r.id+" · "+r.title+" · "+label,r.id,false,selected===r.id));
    if (host.hidden) continue;
    const highlight=state==="critical" ? state : change?r.change:state;
    const btn=button(node("div","line",node("code","dim",r.id+" · "+r.group),tag(highlight)),()=>{
      if (selected===r.id) return;
      for (const el of host.children) el.setAttribute("aria-pressed",String(el===btn));
      picker.value=selected=r.id;
      active=null;
      detail(r);
    },"case");
    btn.append(node("strong","",r.title));
    const user=question(r.candidate.events);
    if (user && user!==r.title && !repeated.has(user)) btn.append(node("span","snippet",user));
    btn.setAttribute("aria-pressed",String(selected===r.id));
    host.append(btn);
  }
  if (!host.hidden) {
    const choice=host.children[picker.selectedIndex];
    host.scrollTop=choice.offsetTop-(host.clientHeight-choice.offsetHeight)/2;
  }
  detail(row);
}


function duplicateQuestions(rows) {
  const seen=new Set(), repeated=new Set();
  for (const row of rows) {
    const text=question(row.candidate.events);
    if (seen.has(text)) repeated.add(text);
    seen.add(text);
  }
  return repeated;
}

function caseMatrix(rows,repeated) {
  const {variants,reports}=experiment;
  const columns=reports.map(run=>new Map(run.rows.map(r=>[r.id,r.candidate])));
  const role=i=>i===referenceIndex?"reference":i===variantIndex?"current":"";
  const head=node("tr","",node("th","",t("用例 / 场景","Case / Scenario")));
  const body=node("tbody");
  const table=node("table","",node("thead","",head),body);
  table.style.setProperty("--runs",columns.length);
  const pair=variants[referenceIndex].name+" → "+variants[variantIndex].name;
  table.setAttribute("aria-label",t("变化按 "+pair+" 计算","Changes from "+pair));
  variants.forEach((v,i)=>{
    const name=node("code","",v.name);
    const fields=[[t("模型","Model"),v.model],[t("提示词","Prompt"),v.prompt],[t("版本","Version"),v.version]].filter(([,value])=>value);
    const config=fields.length ? node("details","",node("summary","",name),
      ...fields.map(([key,value])=>node("small","",key+" · "+value))) : name;
    const {pass,total}=v.summary;
    const bar=node("progress");
    bar.max=total;
    bar.value=pass;
    bar.setAttribute("aria-hidden","true");
    const group=i===referenceIndex?t("对照","Reference"):i===variantIndex?t("当前","Current"):"";
    const scope=rows.length<total?t("全量 ","Overall "):"";
    head.append(node("th",role(i),config,bar,node("span","",scope+pass+"/"+total+t(" 通过"," passed")),
      group?node("b","",group):""));
  });
  head.append(node("th","",t("变化","Change")));
  for (const th of head.children) th.scope="col";
  for (const row of rows) {
    const text=question(row.candidate.events);
    const link=button(node("code","",row.id),()=>openCase(row.id));
    link.append(" · "+row.group,node("span","",repeated.has(text)?row.title:text||row.title));
    if (selected===row.id) link.setAttribute("aria-current","true");
    const label=node("th","",link);
    label.scope="row";
    const tr=node("tr",row.id===selected?"chosen":"",label);
    columns.forEach((column,i)=>{
      const {status,score}=column.get(row.id);
      tr.append(node("td",role(i),node("span",status,labels[status])," · "+scoreText(score)));
    });
    tr.append(node("td","",tag(row.change)));
    body.append(tr);
  }
  const box=node("div","case-matrix",table);
  box.tabIndex=0;
  box.setAttribute("role","region");
  box.setAttribute("aria-label",t("实验矩阵","Experiment matrix"));
  return box;
}

function matrix(variants, comparable) {
  for (const id of ["referenceLabel","swap","toggleMatrix"]) $(id).hidden=!comparable;
  $("matrix").hidden=variants.length===1;
  const paired=comparable && variants.length>1;
  document.querySelector('[data-mode="grid"]').hidden=!paired;
  document.querySelector('[data-mode="trace"]').textContent=paired?t("双轨对照","Compare traces"):t("执行轨迹","Trace");
  $("toggleMatrix").setAttribute("aria-expanded","false");
  const grid=$("variants");
  grid.hidden=true;
  grid.replaceChildren();
  if (variants.length===1) return;
  for (const control of [$("reference"),$("current")]) {
    control.replaceChildren(...variants.map(({name,summary},i)=>
      new Option(name+" · "+summary.pass+"/"+summary.total,i)));
  }
  if (!comparable) return;
  const fields=t(["配置","模型","提示词","版本","通过数","较对照组"],
    ["Variant","Model","Prompt","Version","Passed","vs. ref."]);
  grid.append(node("div","variant fields",...fields.map(text=>node("span","",text))));
  variants.forEach((v,i)=>{
    const row = node("button","variant",
      node("strong","",v.name),node("span","",v.model||"—"),
      node("span","prompt",v.prompt||"—"),node("code","",v.version||"—"),
      node("b","",v.summary.pass+" / "+v.summary.total),node("b","delta"));
    row.onclick=()=>choosePair($("reference").selectedIndex,i);
    grid.append(row);
  });
}
function syncPair(left=referenceIndex,right=variantIndex) {
  selectedPair=[left,right];
  if (left!==referenceIndex || right!==variantIndex) {
    $("scope").textContent=t("正在切换…","Switching…");
  } else if (report) {
    $("scope").replaceChildren(report.summary.gate ?
      tag("pass",t("当前组通过","Current passed")) : tag("fail",t("当前组未通过","Current failed")));
  }
  $("reference").selectedIndex=left;
  $("current").selectedIndex=right;
  for (const id of ["reference","current"]) {
    const control=$(id);
    control.title=control.selectedOptions[0]?.text || "";
  }
}
function showPair(left,right,view) {
  active=null;
  referenceIndex=left;
  variantIndex=right;
  report=view;
  syncPair();
  const configs=experiment.variants;
  $("variants").querySelectorAll("button").forEach((row,i)=>{
    row.setAttribute("aria-pressed",String(i===right));
    const delta=configs[i].summary.pass-configs[left].summary.pass;
    const cell=row.querySelector(".delta");
    cell.className="delta "+(i===left?"tag base":delta>0?"good":delta<0?"bad":"");
    cell.textContent=i===left?t("对照组","Ref."):(delta>0?"+":"")+delta+t(" 条","");
  });
  summary(view.summary);
  breakdown();
  list();
}
async function pairReport(left,right) {
  const current=experiment.reports[right];
  if (left<=0) return current;
  const base=experiment.reports[left];
  // Only decisions cross the wire. The original events stay in the loaded report.
  const decisions=run=>run.rows.map(({id,candidate})=>({
    id,status:candidate.status,complete:candidate.complete
  }));
  const diff=await api("/api/compare",{baseline:decisions(base),candidate:decisions(current)});
  const before=new Map(base.rows.map(r=>[r.id,r.candidate]));
  return {summary:diff.summary,rows:current.rows.map((r,i)=>({
    ...r,baseline:before.get(r.id),change:diff.rows[i].change
  }))};
}
function choosePair(left,right) {
  if (left===right) [right,left]=selectedPair;
  syncPair(left,right);
  update(async()=>{
    const view=await pairReport(left,right);
    return ()=>showPair(left,right,view);
  }, syncPair);
}

// Match the CLI aggregate schema. Never copy a report object or custom labels.
function aggregate(reports) {
  if (!Array.isArray(reports) || !reports.length) return null;
  const runs=[];
  for (const run of reports) {
    const {total,pass,fail,critical,unknown,regressed,fixed,baseline_pass,gate}=run?.summary||{};
    const counts=[total,pass,fail,critical,unknown,regressed,fixed];
    if (baseline_pass!==null) counts.push(baseline_pass);
    if (counts.some(n=>!Number.isSafeInteger(n) || n<0 || n>total) || total===0 ||
        pass+fail+critical+unknown!==total || gate!==(pass===total)) return null;
    runs.push({total,pass,fail,critical,unknown,regressed,fixed,baseline_pass,gate});
  }
  return {schema:"agent-eval.aggregate.v1",runs};
}
function prepareDownloads(raw,reports,comparable) {
  const stats=comparable ? aggregate(reports) : null;
  $("exportStats").disabled=!comparable;
  $("exportStats").onclick=()=>{
    if (stats) download(JSON.stringify(stats,null,2)+"\n","aggregate.json");
    else showError(Error(t("原报告的汇总数据不完整或无效，无法导出统计。",
      "Missing or invalid report counts. Cannot export the aggregate.")));
  };
  $("export").onclick=()=>download(raw,"experiment.json");
}

function openReport(raw, text, title, savedName="", comparable=true, sourceKey="") {
  const result=parseReport(raw);
  $("numberNote").hidden=!!JSON.rawJSON;
  prepareDownloads(raw,result.reports,comparable);
  linkLanguage(sourceKey);
  if (!comparable) {
    // Retain each historical verdict, but hide changes that cannot be reproduced.
    for (const run of result.reports) {
      run.summary.baseline_pass=null;
      for (const row of run.rows) {
        row.baseline=null;
        row.change="single";
      }
    }
    title+=t(" · 旧版对照不可用"," · Legacy comparison unavailable");
  }
  experiment = result;
  dataset = text;
  datasetName = savedName;
  sourceName = title;
  const variants = result.variants;
  const runs = variants.length===1 ? result.reports : result.reports.slice(1);
  const blocked = runs.filter(run=>!run.summary.gate).length;
  const scope = variants.length>1 ? t("原始门禁","Original gate") : t("门禁","Gate");
  const failed = runs.length>1 ? scope+" · "+blocked+t(" 组未通过"," failed") : scope+t("未通过"," failed");
  $("gateTip").textContent=variants.length>1 ?
    t("首组为原始基线，其余组全部通过才放行。切换对照组只影响当前视图。",
      "The first variant is the original baseline. All others must pass. Switching the reference only changes this view.") :
    t("全部用例通过即放行。","All cases must pass.");
  if (!comparable) $("gateTip").textContent=t("旧报告无法对照或导出汇总。可逐组查看判定或导出原报告。",
    "Comparison and counts export are unavailable for this older report. Inspect each variant or export the original.");
  $("gate").replaceChildren(blocked ? tag("fail",failed) : tag("pass",scope+t("通过"," passed")));
  const [v] = variants;
  const source = variants.length>1 ? "" :
    [v.name===t("候选版","Candidate")?"":v.name,v.model,v.prompt,v.version].filter(Boolean).join(" / ");
  $("origin").textContent = [title,source].filter(Boolean).join("  /  ");
  $("filter").replaceChildren(new Option(labels.all,"all"),choices(t("本组判定","Current result"),"blocked","pass","fail","critical","unknown"));
  if (comparable && variants.length>1) $("filter").append(choices(t("对照变化","Change vs. reference"),"regressed","fixed","inconclusive"));
  mode="inspect";
  $("search").value=$("group").value="";
  $("editor").close();
  navigate("report");
  $("slices").hidden=true;
  matrix(variants,comparable);
  const last=variants.length-1;
  const rows=result.reports[last].rows;
  selected=(rows.find(r=>r.change==="regressed") || rows.find(r=>r.candidate.status!=="pass") ||
    rows.find(r=>r.change==="fixed") || rows[0]).id;
  showPair(comparable?0:-1,last,result.reports[last]);
  for (const id of ["openExports","export","store","storeCurrent"]) $(id).disabled=false;
}

class InputError extends Error {}

function showError(e) {
  const el = $($("editor").open ? "invalid" : $("action").open ? "warning" : "error");
  el.textContent = e.message;
  el.hidden = false;
  if ($("editor").open && e instanceof InputError) {
    $("source").setAttribute("aria-invalid","true");
    $("source").focus();
  }
  if (!experiment && page==="report") $("origin").textContent=t("尚未载入实验","No experiment loaded");
}
async function fetchResponse(path, body) {
  const options=body===undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:typeof body==="string" ? body : JSON.stringify(body)
  };
  let response;
  try {response=await fetch(path,options);}
  catch {
    throw Error(t("无法连接本地工作台，请确认服务正在运行。",
      "Cannot reach the local workbench. Check that the server is running."));
  }
  if (!response.ok) {
    if (response.status===404 && path==="/input.json")
      throw Error(t("未找到启动输入。请用 agent-eval serve 文件名.json 启动，或导入 JSON。",
        "No startup input. Use agent-eval serve input.json --lang en or import JSON."));
    if (response.status===413)
      throw new InputError(t("数据超过工作台的 2 MiB 限制，请精简输入或使用命令行。",
        "Data exceeds 2 MiB. Reduce the input or use the CLI."));
    if (response.status===404 && /^\/api\/(tasks|datasets)\/\d+/.test(path))
      throw Error(t("未找到该记录，请刷新列表。","Record not found. Refresh the list."));
    const data = await response.json().catch(()=>({}));
    if (data.error && response.status===400 && path.startsWith("/api/experiment"))
      throw new InputError(t("请检查输入。","Check the input. ")+data.error);
    throw Error(data.error || t("请求失败 · HTTP ","Request failed · HTTP ")+response.status);
  }
  return response;
}
async function api(path, body, asText=false) {
  const response=await fetchResponse(path,body);
  return asText ? response.text() : response.json();
}
function download(text,file) {
  const a=node("a");
  a.href=URL.createObjectURL(new Blob([text],{type:"application/json"}));
  a.download=file;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}

async function update(load, onError) {
  const seq=++request;
  clearTimeout(timer);
  $("error").hidden=true;
  try {
    const draw = await load();
    if (seq===request) draw();
  } catch (e) {
    if (seq===request) {
      onError?.();
      showError(e);
    }
  }
}
function score(input, title, savedName="", sourceKey="") {
  if (experiment) syncPair();
  update(async()=>{
    const text=await input();
    if (!text.trim()) throw new InputError(t("请输入 JSON 评测数据。","Enter JSON evaluation data."));
    const result=await api(english?"/api/experiment?lang=en":"/api/experiment",text,true);
    return ()=>openReport(result,text,title,savedName,true,sourceKey);
  });
}
function demo(name,title) {
  const suffix=english && name==="handoff"?"?lang=en":"";
  score(()=>api("/"+name+".json"+suffix,undefined,true),title,"",name);
}
function actions(...buttons) {
  return node("div","tools",...buttons);
}
function button(label,click,cls="") {
  const btn=node("button",cls,label);
  btn.onclick=click;
  return btn;
}
function when(iso) {
  const date=new Date(iso);
  return isNaN(date) ? iso : date.toLocaleString(t("zh-CN","en-GB"),{hour12:false});
}
function action(title,context,field,value,confirm,submit) {
  const input=$("nameInput");
  $("warning").hidden=true;
  $("actionTitle").textContent=title;
  $("context").textContent=context;
  $("nameField").hidden=!field;
  $("nameLabel").textContent=field;
  input.disabled=!field;
  input.value=Array.from(value).slice(0,128).join("");
  input.setAttribute("aria-invalid","false");
  input.oninput=()=>{
    input.setAttribute("aria-invalid","false");
    $("warning").hidden=true;
  };
  $("accept").textContent=confirm;
  $("accept").className=field?"primary":"danger";
  $("actionForm").onsubmit=async e=>{
    e.preventDefault();
    if ($("accept").disabled) return;
    const name=input.value.trim();
    if (field && (!name || Array.from(name).length>128)) {
      input.setAttribute("aria-invalid","true");
      showError(Error(t("名称须为 1 至 128 个字符。","Enter a name of 1 to 128 characters.")));
      input.focus();
      return;
    }
    $("warning").hidden=true;
    input.readOnly=true;
    $("accept").disabled=true;
    $("cancelAction").disabled=true;
    try {
      const target=await submit(name);
      $("action").close();
      navigate(target);
    } catch (error) {showError(error);}
    finally {
      input.readOnly=false;
      $("accept").disabled=false;
      $("cancelAction").disabled=false;
    }
  };
  $("action").showModal();
  if(field) input.select();
}
function store() {
  const input=dataset, source=experiment;
  action(t("保存数据集","Save dataset"),sourceName+t(" · 同名新增版本"," · Reuse a name to add a version"),
    t("数据集名称","Dataset name"),datasetName,t("保存","Save"),async name=>{
    await api("/api/datasets",'{"name":'+JSON.stringify(name)+',"data":'+input+'}');
    if (experiment===source) datasetName=name;
    return "datasets";
  });
}
function startTask(id,title,defaultName) {
  action(t("发起评测任务","Start evaluation"),t("数据集 · ","Dataset · ")+title,
    t("任务名称","Run name"),defaultName,t("开始评测","Start"),async name=>{
    await api("/api/tasks",{name,dataset_id:id,lang:english?"en":"zh"});
    return "tasks";
  });
}
function showDatasets(items) {
  const host=$("sets");
  host.replaceChildren();
  if (!items.length) host.append(node("p","blank",t("暂无数据集","No datasets yet")));
  for (const item of items) {
    const path="/api/datasets/"+item.id;
    const title=item.name+" · v"+item.revision;
    const load=()=>api(path+"/input",undefined,true);
    const info=node("div","",node("h3","",item.name," ",tag("base","v"+item.revision)),
                    node("small","",when(item.created_at)+" · #"+item.id));
    host.append(node("article","record",info,actions(
      button(t("预览评分","Preview scores"),()=>score(load,title,item.name)),
      button(t("下载输入","Download input"),async()=>{
        try {download(await load(),"dataset-"+item.id+".json");}
        catch(e){showError(e);}
      }),
      button(t("发起任务","Start run"),()=>startTask(item.id,title,item.name),"primary")
    )));
  }
}

async function taskView(task) {
  const [response,text] = await Promise.all([
    fetchResponse("/api/tasks/"+task.id+"/result"),
    api("/api/datasets/"+task.dataset_id+"/input",undefined,true)
  ]);
  const result=await response.text();
  const comparable=response.headers.get("X-Comparison")!=="unavailable";
  const source=task.dataset_name+" · v"+task.revision;
  const title=task.name===task.dataset_name || task.name===source ? source : task.name+" · "+source;
  return ()=>openReport(result,text,t("历史报告 #","Run #")+task.id+" · "+title,task.dataset_name,comparable);
}
function showTasks(items) {
  const host=$("history");
  const focused=document.activeElement;
  const focusedRow=focused?.parentElement?.id;
  const states=english ?
    {queued:"Queued",running:"Running",failed:"Failed",cancelled:"Cancelled",completed:"Report ready"} :
    {queued:"排队中",running:"运行中",failed:"执行失败",cancelled:"已取消",completed:"报告已生成"};
  host.replaceChildren();
  if (!items.length) host.append(node("p","blank",t("暂无任务","No runs yet")));
  let pending=false;
  for (const task of items) {
    const info=node("div","",node("h3","",task.name," ",tag(task.status,states[task.status])),
      node("small","","#"+task.id+" · "+when(task.created_at)+" · "+task.dataset_name+" v"+task.revision));
    if (task.error) info.append(node("p","bad",task.error));
    const controls=actions();
    controls.id="task-actions-"+task.id;
    const path="/api/tasks/"+task.id;
    if (["queued","running"].includes(task.status)) {
      pending=true;
      controls.append(button(t("取消任务","Cancel run"),async()=>{
        const seq=request;
        try {
          await api(path+"/cancel",{});
          if (page==="tasks" && seq===request) navigate("tasks");
        } catch(e) {
          if (page==="tasks" && seq===request) showError(e);
        }
      }));
    } else {
      if(task.status==="completed") {
        controls.append(button(t("查看报告","View report"),()=>update(()=>taskView(task)),"primary"));
      }
      controls.append(
        button(t("重新评测","Rerun"),()=>startTask(task.dataset_id,task.dataset_name+" · v"+task.revision,task.name)),
        button(t("删除","Delete"),()=>action(t("删除任务记录","Delete run"),
          t("确认删除 #"+task.id+"「"+task.name+"」和对应报告？数据集将保留。",
            "Delete run #"+task.id+" “"+task.name+"” and its report? The dataset will be kept."),
          "","",t("确认删除","Delete"),async()=>{
            await api(path+"/delete",{});
            return "tasks";
          }),"bad"));
    }
    host.append(node("article","record",info,controls));
    if (controls.id===focusedRow) {
      const button=[...controls.children].find(btn=>btn.textContent===focused.textContent);
      (button || controls.children[0]).focus({preventScroll:true});
    }
  }
  if (pending && page==="tasks") timer=setTimeout(()=>navigate("tasks"),1500);
}
function navigate(view) {
  clearTimeout(timer);
  request++;
  page=view;
  $("error").hidden=true;
  for(const btn of document.querySelectorAll("[data-view]")) {
    const enabled=btn.dataset.view===view;
    if (enabled) btn.setAttribute("aria-current","page");
    else btn.removeAttribute("aria-current");
    $(btn.dataset.view).hidden=!enabled;
  }
  if (view==="report") {
    if (!experiment) initial();
    else syncPair();
    return;
  }
  update(async()=>{
    const rows=await api("/api/"+view);
    rows.sort((a,b)=>b.id-a.id);
    return ()=>view==="tasks"?showTasks(rows):showDatasets(rows);
  });
}
const examples={
  handoff:["并行取件 · 回执核对","Parallel pickups"],
  demo:["协作示例 · 合成轨迹","Collaboration · Synthetic traces"],
  swarm:["LangGraph Swarm · 已采集轨迹","LangGraph Swarm · Replay"],
  support:["工单脚本 · 本地执行","Support · Local run"],
  order:["路由退化 · 已采集轨迹","Routing · Replay"],
  retry:["预约脚本 · 本地执行","Booking · Local run"]
};
function initial() {
  const chosen=params.get("example");
  if (Object.hasOwn(examples,chosen)) return $(chosen).onclick();
  if (params.get("input")==="1") return demo("input",t("命令行输入 · 启动快照","CLI input · Startup snapshot"));
  update(async()=>{
    const tasks=await api("/api/tasks");
    const last=tasks.filter(t=>t.status==="completed").sort((a,b)=>b.id-a.id)[0];
    return last ? taskView(last) : ()=>$("handoff").click();
  });
}

for (const help of document.querySelectorAll(".help")) {
  const trigger = help.querySelector("button");
  const tip = help.querySelector('[role="tooltip"]');
  const hide = ()=>{tip.hidden=true;};
  help.onpointerenter = e=>{if(e.pointerType==="mouse") tip.hidden=false;};
  help.onpointerleave = e=>{if(e.pointerType==="mouse" && !trigger.matches(":focus-visible")) hide();};
  trigger.onfocus = ()=>{if(trigger.matches(":focus-visible")) tip.hidden=false;};
  trigger.onblur = hide;
  trigger.onclick = ()=>{trigger.focus(); tip.hidden=false;};
}
document.addEventListener("keydown", e=>{
  if (e.key!=="Escape") return;
  for (const tip of document.querySelectorAll(".help [role=tooltip]:not([hidden])")) {
    e.preventDefault();
    tip.hidden=true;
  }
});
for(const btn of document.querySelectorAll("[data-view]")) btn.onclick=()=>navigate(btn.dataset.view);
$("refreshSets").onclick=$("selectSet").onclick=()=>navigate("datasets");
$("refreshTasks").onclick=()=>navigate("tasks");
$("store").onclick=$("storeCurrent").onclick=store;
$("cancelAction").onclick=()=>$("action").close();
$("action").oncancel=e=>{if ($("accept").disabled) e.preventDefault();};
$("reference").onchange=$("current").onchange=()=>choosePair($("reference").selectedIndex,$("current").selectedIndex);
$("swap").onclick=()=>choosePair($("current").selectedIndex,$("reference").selectedIndex);
$("toggleMatrix").onclick=()=>{
  $("variants").hidden=!$("variants").hidden;
  $("toggleMatrix").setAttribute("aria-expanded",String(!$("variants").hidden));
};
$("group").onchange=$("filter").onchange=list;
$("search").oninput=list;
$("picker").onchange=()=>{ selected=$("picker").value; active=null; list(); };
for (const control of modes) control.onclick=()=>showMode(control.dataset.mode);
for (const [name,titles] of Object.entries(examples)) {
  $(name).onclick=()=>demo(name,t(...titles));
}
$("upload").onclick=()=>$("file").click();
$("file").onchange=e=>{
  const file=e.target.files[0];
  if (!file) return;
  e.target.value="";
  if(file.size>2097152) return showError(Error(t("文件超过 2 MiB，请使用命令行","File exceeds 2 MiB. Use the CLI.")));
  score(async()=>{
    const bytes=await file.arrayBuffer();
    try {return new TextDecoder("utf-8",{fatal:true}).decode(bytes);}
    catch {throw Error(t("文件编码无效，请选择 UTF-8 JSON 文件。","Choose a UTF-8 JSON file."));}
  },file.name);
};
$("edit").onclick=()=>{
  // Pause page loads and history polling while the editor owns the view.
  clearTimeout(timer);
  request++;
  if (experiment) syncPair();
  $("invalid").hidden=true;
  $("source").value=dataset;
  $("source").setAttribute("aria-invalid","false");
  $("editor").showModal();
};
$("source").oninput=()=>{
  // A score (or validation error) belongs only to the submitted draft.
  request++;
  $("invalid").hidden=true;
  $("source").setAttribute("aria-invalid","false");
};
$("close").onclick=$("editor").oncancel=()=>{
  $("editor").close();
  navigate(page);
};
$("save").onclick=()=>download($("source").value,"traces.json");
$("run").onclick=()=>{
  $("invalid").hidden=true;
  score(()=>$("source").value,t("本地编辑","Local edit"),datasetName);
};
initial();
