"use strict";
const params=new URLSearchParams(location.search);
const english=params.get("lang")==="en";
const lang=english ? "?lang=en" : "";
const t=(zh,en)=>english ? en : zh;
const $=id=>document.getElementById(id);
if (english) {
  document.documentElement.lang="en";
  for (const el of document.querySelectorAll("[data-en]")) el.textContent=el.dataset.en;
  for (const attr of ["aria-label","placeholder","href","title"]) {
    const key="data-en-"+attr;
    for (const el of document.querySelectorAll("["+key+"]")) el.setAttribute(attr,el.getAttribute(key));
  }
}
function node(tag,cls,...children) {
  const el=document.createElement(tag);
  if (cls) el.className=cls;
  el.append(...children);
  return el;
}
function button(label,click,cls="") {
  const el=node("button",cls,label);
  el.onclick=click;
  return el;
}
const labels={
  all:t("全部结果","All outcomes"),missed:t("未答对","Not correct"),
  correct:t("正确","Correct"),wrong:t("错误","Wrong"),invalid:t("格式无效","Invalid format"),error:t("请求错误","Request error"),
  fixed:t("修复","Fixed"),regressed:t("退化","Regressed"),inconclusive:t("无法比较","Inconclusive"),same:t("对错未变","Same pass/fail")
};
const statuses=["correct","wrong","invalid","error"];
const changes=["regressed","fixed","inconclusive"];
const metrics={
  choice:t("只接受一个选项字母","One option letter only"),
  number:t("按数值判分","Numeric match"),
  exact:t("去除首尾空白后严格匹配","Exact match after trimming"),
  json:t("比较 JSON 结构、类型与值","Match JSON structure, types and values")
};
const display=value=>typeof value==="string" ? value : JSON.stringify(value);
const numeric=value=>Number(JSON.isRawJSON?.(value) ? value.rawJSON : value);
const percent=value=>value==null ? "—" : (100*numeric(value)).toFixed(1)+"%";
const count=(summary,status)=>summary[status==="error"?"errors":status];
const rowKey=row=>JSON.stringify([row.id,row.trial]);
const choiceMode=()=>report.runs[0].protocol==="choice-likelihood";
const label=key=>key==="error" && choiceMode() ? t("未判定","Unscored") : labels[key];
const badge=key=>node("span","tag "+key,label(key));
let report, reference, current, sampleInfo, visible=[], selected=0, panel="overview", request=0, imported=false;

function usage(run,key,field="total") {
  const item=run.usage[key];
  if (!item?.n || item[field]==null) return "—";
  const n=numeric(item[field]);
  const value=n!==0 && Math.abs(n)<1e-8 ? n.toExponential(2) :
    n.toLocaleString("en-US",{maximumFractionDigits:key==="cost_usd" ? 8 : 2});
  return item.n===run.summary.total ? value : value+" ("+item.n+"/"+run.summary.total+")";
}

function distribution(summary) {
  const bar=node("div","distribution"), totals=node("div","totals");
  const chart=node("div","",bar,totals);
  chart.setAttribute("role","img");
  chart.title=statuses.map(key=>label(key)+" "+count(summary,key)).join(" · ");
  chart.setAttribute("aria-label",chart.title);
  for (const key of statuses) {
    const n=count(summary,key);
    totals.append(node("span",key,n));
    if (n) {
      const part=node("span",key);
      part.style.flexGrow=n;
      bar.append(part);
    }
  }
  return chart;
}
function table(headings,rows,cls=panel) {
  const head=node("tr"), body=node("tbody");
  for (const heading of headings) {
    const cell=node("th","",heading);
    cell.scope="col";
    head.append(cell);
  }
  for (const row of rows) {
    const tr=node("tr");
    row.forEach((value,i)=>{
      const cell=node(i?"td":"th","",value);
      if (i) cell.setAttribute("data-label",headings[i]);
      else cell.scope="row";
      tr.append(cell);
    });
    body.append(tr);
  }
  return node("table",cls,node("thead","",head),body);
}
function runName(run) {
  const title=node("span","run-name",run.name);
  if (run===report.runs[0] && report.runs.length>1)
    title.append(node("small","tag",t("基准","Reference")));
  return title;
}
function drawBoard() {
  const {dataset,runs}=report;
  for (const tab of document.querySelectorAll("[data-panel]"))
    tab.setAttribute("aria-pressed",String(tab.dataset.panel===panel));
  $("legend").hidden=panel!=="overview";
  const model=t("运行","Run"), tokens=t("输入 / 输出 tokens","Input / output tokens");
  const cost=t("费用 USD","Cost USD");
  if (panel==="overview") {
    $("board").replaceChildren(table([model,t("全量准确率","Accuracy"),t("判定分布","Outcomes"),
      t("覆盖率","Coverage"),"P95 ms",tokens,cost],runs.map(run=>{
      const s=run.summary;
      return [runName(run),node("span","accuracy",node("b","",percent(s.accuracy)),node("small","",s.correct+"/"+s.total)),
        distribution(s),percent(s.coverage),usage(run,"duration_ms","p95"),
        usage(run,"input_tokens")+" / "+usage(run,"output_tokens"),usage(run,"cost_usd")];
    })));
  } else if (panel==="categories") {
    const byName=runs.map(run=>new Map(run.groups.map(g=>[g.name,g])));
    const rows=runs[0].groups.map(({name})=>[button(name,()=>preset("all",name),"link"),...byName.map(groups=>{
      const g=groups.get(name);
      return percent(g.accuracy)+" · "+g.correct+"/"+g.total;
    })]);
    rows.push([t("分类等权平均","Macro average"),...runs.map(r=>percent(r.summary.macro_accuracy))]);
    $("board").replaceChildren(table([t("分类 · 全量准确率","Category · accuracy"),...runs.map(r=>r.name)],rows));
  } else if (panel==="resources") {
    $("board").replaceChildren(table([model,t("模型调用","Calls"),"P50 ms","P95 ms",tokens,cost,t("每答对一次 USD","USD / correct")],
      runs.map(r=>[runName(r),usage(r,"model_calls"),usage(r,"duration_ms","p50"),usage(r,"duration_ms","p95"),
        usage(r,"input_tokens")+" / "+usage(r,"output_tokens"),usage(r,"cost_usd"),usage(r,"cost_usd","per_success")])),
      node("p","note",t("— 表示未记录或不可计算。括号内为有记录的次数 / 总次数，部分数据不宜直接比较。",
        "— means unavailable. Parentheses show recorded / total trials. Avoid comparing partial figures.")));
  } else {
    const source=node("p","note",dataset.name+" · "+dataset.split+" · v"+dataset.version,
      node("code","",t("题集 ","Dataset ")+"SHA-256  "+dataset.sha256));
    if (dataset.source) source.append(node("code","",dataset.source));
    if (dataset.source_sha256) source.append(node("code","",t("源文件 ","Source ")+"SHA-256  "+dataset.source_sha256));
    if (dataset.license) source.append(node("code","",dataset.license));
    if (dataset.canary) source.append(node("code","",dataset.canary));
    $("board").replaceChildren(source,
      table([model,t("模型 / 版本","Model / version"),t("协议","Protocol"),t("参数","Settings"),
        t("已判定准确率","Scored accuracy"),t("重复试验","Repeatability")],runs.map(r=>{
        const k=r.reliability;
        return [runName(r),[r.model,r.version].filter(Boolean).join(" / ")||"—",r.protocol||"—",
          node("code","",display(r.settings)),percent(r.summary.scored_accuracy),
          k ? k.k+t(" 次 · 至少一次正确 "," trials · any ")+k.any_pass+"/"+k.scenarios+
            t(" · 全部正确 "," · all ")+k.all_pass+"/"+k.scenarios : "—"];
      })),
      node("p","note",t("全量准确率 = 正确数 / 总次数。覆盖率 = 已判定次数 / 总次数。已判定准确率仅统计有判定的试次。",
        "Accuracy uses all trials. Coverage is the fraction scored. Scored accuracy only uses those trials. ")+
        (choiceMode() ? t("最高分并列时不作判定。","A tie for the highest score gives no decision.") :
          t("格式无效计错，请求错误不作判定。","Invalid formats count as wrong. Request errors give no decision."))));
  }
}

function preset(outcome,category="") {
  $("filter").value=outcome;
  $("group").value=category;
  $("search").value="";
  list();
  $("filter").focus();
}
function chooseRun(keepKey) {
  current=report.runs[$("run").selectedIndex];
  const {paired,summary}=current;
  const keys=["all","missed",...statuses];
  if (paired) keys.push(...changes,"same");
  $("filter").replaceChildren(...keys.map(key=>new Option(label(key),key)));
  $("reference").textContent=paired ? t("对比基准 ","vs. ")+report.runs[0].name : "";
  const line=$("changes");
  line.replaceChildren();
  if (paired) {
    const delta=numeric(paired.delta_pp);
    const value=paired.delta_pp==null ? "—" : (delta>0 ? "+" : "")+delta.toFixed(1)+" pp";
    line.append(node("span","delta",paired.comparable+t(" 次可比"," matched"),
      node("b","",t("准确率变化 ","Δ accuracy ")+value)));
  }
  for (const key of paired ? changes : statuses) {
    const n=paired ? paired[key] : count(summary,key);
    const action=button(label(key)+" "+n,()=>preset(key),"outcome "+key);
    action.disabled=!n;
    line.append(action);
  }
  $("group").value=$("search").value="";
  $("filter").value="all";
  list(keepKey);
}
function matches(row,filter,category,query) {
  if (category && row.category!==category) return false;
  if (filter==="missed" ? row.status==="correct" :
    filter!=="all" && filter!==row.status && filter!==row.change) return false;
  if (!query) return true;
  const base=current.paired && reference.get(rowKey(row));
  return [row.id,row.prompt,row.text,display(row.answer),row.error,base?.text,base?.error].some(
    value=>value!=null && String(value).toLowerCase().includes(query));
}
function priority(row) {
  if (row.change==="regressed") return 0;
  if (row.change==="fixed") return 1;
  return row.status==="correct" ? 3 : 2;
}
function trial(row) {
  return current.reliability || row.trial>1 ? " · "+t("第 "+row.trial+" 次","Trial "+row.trial) : "";
}
function list(keepKey) {
  const query=$("search").value.trim().toLowerCase();
  visible=current.rows.filter(row=>matches(row,$("filter").value,$("group").value,query))
    .sort((a,b)=>priority(a)-priority(b));
  $("count").textContent=visible.length+"/"+current.rows.length;
  const aside=$("list"), picker=$("picker");
  aside.replaceChildren();
  aside.scrollTop=0;
  picker.replaceChildren();
  picker.hidden=!visible.length;
  visible.forEach((row,i)=>{
    const key=changes.includes(row.change) ? row.change : row.status;
    const title=row.id+" · "+row.category+trial(row);
    const btn=button(node("span","line",node("code","",title),badge(key)),()=>showRow(i),"case");
    btn.setAttribute("aria-pressed","false");
    btn.setAttribute("aria-controls","detail");
    btn.append(node("span","snippet",row.prompt.slice(0,180)));
    aside.append(btn);
    picker.append(new Option(title+" · "+label(key)+" · "+row.prompt.slice(0,70),String(i)));
  });
  const index=keepKey ? visible.findIndex(row=>rowKey(row)===keepKey) : 0;
  showRow(Math.max(index,0));
  if (index>0) aside.scrollTop=aside.children[index].offsetTop;
}
function answer(run,row) {
  if (!row) return node("div","answer",run.name,t("缺少对应试次","No matching trial"));
  const head=node("div","line",node("strong","",run.name),badge(row.status));
  const text=row.error??row.text;
  let reply=text.trim() ? text : t("空白回答 ","Blank reply ")+JSON.stringify(text);
  if (choiceMode()) {
    if (row.error==="tied_options") reply=t("最高分并列，未选择","Highest scores tied · no selection");
    else if (!row.error) reply=t("选中 ","Selected ")+text;
  }
  const card=node("div","answer "+row.status,head,node("p","",reply));
  if (choiceMode() && row.option_logprobs) {
    const scores=node("div","option-scores");
    row.option_logprobs.forEach((score,i)=>{
      const letter=String.fromCharCode(65+i);
      scores.append(node("code",letter===row.text?"chosen":"",letter+"  "+display(score)));
    });
    card.append(node("span","dim",t("分数越高，模型越倾向选它（对数概率）","Higher scores mean a stronger preference (log probabilities)")),scores);
  }
  if (row.prediction!=null && display(row.prediction)!==text)
    card.append(node("code","",t("判分值 ","Parsed ")+display(row.prediction)));
  const {duration_ms,input_tokens,output_tokens,cost_usd}=row.usage || {};
  const meta=[];
  if (duration_ms!=null) meta.push(display(duration_ms)+" ms");
  if (input_tokens!=null || output_tokens!=null)
    meta.push(display(input_tokens??"—")+" / "+display(output_tokens??"—")+" tokens");
  if (cost_usd!=null) meta.push("$"+display(cost_usd));
  if (meta.length) card.append(node("small","",meta.join(" · ")));
  return card;
}
function showRow(i,step=0) {
  const detail=$("detail"),row=visible[i];
  if (!row) {
    detail.replaceChildren(node("div","empty",t("没有匹配的题目","No matching questions"),
      button(t("清除筛选","Clear filters"),()=>preset("all"))));
    return;
  }
  const items=$("list").children;
  items[selected]?.setAttribute("aria-pressed","false");
  selected=i;
  items[i].setAttribute("aria-pressed","true");
  $("picker").selectedIndex=i;
  if (step) items[i].scrollIntoView({block:"nearest"});
  const meta=node("div","case-meta",node("code","",row.id+trial(row)),row.category,node("span","tag",row.metric));
  if (current.paired) meta.append(badge(row.change));
  const pager=node("div","pager");
  for (const step of [-1,1]) {
    const next=button(step<0 ? "‹" : "›",()=>showRow(i+step,step));
    next.setAttribute("aria-label",step<0 ? t("上一题","Previous question") : t("下一题","Next question"));
    next.disabled=!visible[i+step];
    pager.append(next);
  }
  const cards=node("div",current.paired?"answers duo":"answers solo");
  if (current.paired) cards.append(answer(report.runs[0],reference.get(rowKey(row))));
  cards.append(answer(current,row));
  const split=row.metric==="choice" || choiceMode() ? row.prompt.indexOf("\n") : -1;
  const prompt=node("h3","prompt",split<0 ? row.prompt : row.prompt.slice(0,split));
  if (split>=0) prompt.append(node("span","options",row.prompt.slice(split)));
  detail.replaceChildren(node("div","line",meta,pager),prompt,
    node("div","expected",t("参考答案","Reference answer"),node("code","",display(row.answer)),
      node("small","",choiceMode() ? t("选得分最高的一项，并列时不作判定","Highest score wins. Ties are unscored.") : metrics[row.metric])),cards);
  if (step) {
    const direction=visible[i+step] ? step : -step;
    pager.children[direction>0 ? 1 : 0].focus({preventScroll:true});
  }
}

const tooLarge=t("文件或合并后的数据超过 2 MiB。请减少文件数量或改用命令行评分。",
  "Files or combined data exceed 2 MiB. Select fewer files or score with the CLI.");
function checkSize(files) {
  if (files.reduce((n,file)=>n+file.size,0)>2097152) throw Error(tooLarge);
}
// Check each input as a whole, but leave number spellings and duplicate keys for Python.
async function readFile(file,allowLines=false) {
  const data=await file.arrayBuffer();
  let text;
  try { text=new TextDecoder("utf-8",{fatal:true}).decode(data); }
  catch { throw Error(file.name+t(" 不是有效的 UTF-8 文件。"," is not valid UTF-8.")); }
  if (allowLines && /\.jsonl$/i.test(file.name)) {
    const lines=[];
    text.split(/\r\n?|\n/).forEach((line,i)=>{
      if (!line.trim()) return;
      try {
        const row=JSON.parse(line);
        if (!row || typeof row!=="object" || Array.isArray(row)) throw Error();
      } catch {
        throw Error(file.name+t(" 第 "+(i+1)+" 行需要一个 JSON 对象。"," needs a JSON object on line "+(i+1)+"."));
      }
      lines.push(line);
    });
    if (!lines.length) throw Error(file.name+t(" 中没有数据。"," contains no rows."));
    return "["+lines.join(",")+"]";
  }
  let value;
  try { value=JSON.parse(text); }
  catch (error) {
    // Parser messages may quote private file contents. Only show the location.
    const at=/line (\d+) column (\d+)\)?$/.exec(error.message);
    const hint=at ? t("请检查第 "+at[1]+" 行第 "+at[2]+" 列。"," Check line "+at[1]+", column "+at[2]+".") :
      t("请检查引号、逗号和括号。"," Check quotes, commas and brackets.");
    throw Error(file.name+t(" 的 JSON 格式有误。"," is not valid JSON.")+hint);
  }
  if (Array.isArray(value) && !value.length) throw Error(file.name+t(" 中没有数据。"," contains no rows."));
  return text;
}
async function readFiles(files) {
  checkSize(files);
  const parts=[];
  for (const file of files) {
    const text=await readFile(file);
    if (files.length===1) return text;
    parts.push(text.trimStart().startsWith("[") ? text.trim().slice(1,-1) : text);
  }
  return "["+parts.join(",")+"]";
}
const runLabel=file=>file.name.replace(/\.[^.]*$/,"").trim();
function attachHint() {
  const likelihood=$("protocol").value==="choice-likelihood";
  for (const [field,caption] of [["datasetFile","datasetSelection"],["predictionFiles","predictionSelection"]]) {
    const {files}=$(field);
    $(caption).textContent=files.length>1 ? files.length+t(" 份文件"," files") :
      files[0]?.name || t("未选择文件","No file selected");
  }
  $("attachError").hidden=true;
  $("sampleFiles").hidden=likelihood;
  $("predictionHint").textContent=likelihood ?
    t("仅限选择题。用 JSON 数组或 JSONL，每题填写 id 和各选项的得分（option_logprobs，按 A、B… 排列）。",
      "Multiple choice only. Use a JSON array or JSONL with id and option_logprobs for each question, in A, B… order.") :
    t("数组或 JSONL，每题含 id 和 text，失败时改用 error。","Array or JSONL with id and text, or error on failure.");
  const names=Array.from($("predictionFiles").files,runLabel);
  $("runNames").textContent=names.length ? t("运行顺序 · ","Run order · ")+names.join(" → ") : "";
}
async function attachBody() {
  const [dataset]=$("datasetFile").files, files=Array.from($("predictionFiles").files);
  if (!dataset || !files.length) throw Error(t("请选择题集和至少一份回答或得分文件。","Choose a dataset and at least one file of answers or scores."));
  checkSize([dataset,...files]);
  const names=files.map(runLabel), protocol=$("protocol").value;
  if (names.includes("") || new Set(names).size!==names.length)
    throw Error(t("去掉扩展名后，文件名不能为空或重复。","Use distinct, nonempty file names before the extension."));
  const questions=await readFile(dataset,true);
  const runs=[];
  for (const [i,file] of files.entries()) {
    const text=await readFile(file,true);
    if (!text.trimStart().startsWith("["))
      throw Error(file.name+t(" 需要回答数组或 JSONL。原始运行文件请用「导入 JSON」，评分报告仅供查阅。",
        " must be a prediction array or JSONL. Use Import JSON for raw runs. Score reports are read-only."));
    runs.push('{"name":'+JSON.stringify(names[i])+',"predictions":'+text+'}');
  }
  return '{"dataset":'+questions+',"protocol":'+JSON.stringify(protocol)+',"runs":['+runs.join(",")+']}';
}
// Model validators also serve the CLI. Translate only their known diagnostics.
const importHints=new Map([
  ["Use a raw model run, not a score report. Try 'agent-eval model demo'.","请导入原始运行文件（含 schema、dataset、runs）。评分报告仅供查阅。题集和回答分开时，请用「数据集与接入」。"],
  ["Provide name, version, split and a nonempty items array. Check dataset metadata.","请检查题集元数据。name、version、split 应为非空字符串，items 数组至少包含一道题。"],
  ["Item: check the unique id, category, prompt, metric, answer and choices.","请确保 id 唯一且首尾无空格，核对 category、prompt、metric 和 answer。仅选择题需填 choices。"],
  ["Item: provide a list of nonempty choices.","请用数组填写 choices，每个选项都应为非空字符串。"],
  ["Item: check the answer for exact, choice, number or json.","请核对 metric 和 answer。选择题用大写选项字母，数值和精确匹配用字符串，JSON 用对象或数组。"],
  ["Every question must have a prediction or explicit error for each trial.","请核对每题的回答次数。每次试验都应恰有一条记录，失败时填写 error 错误码。若设置了 repeats，次数须与之相符。"],
  ["Prediction: check duplicate IDs and use contiguous trials starting at 1.","请检查 id 和 trial 的组合是否重复。每题的 trial 从 1 连续编号，attempts 应为正整数。"],
  ["Prediction: supply an existing id and exactly one text or error code.","请核对题目 id 和评分方式。「实际回答」只填 text 或 error 其中一项。"],
  ["Prediction: supply an existing id and exactly one option_logprobs or error code.","请核对题目 id 和评分方式。「选项得分」只填 option_logprobs 或 error 其中一项。"],
  ["Dataset fingerprint changed. Use the original questions and reference answers.","题集指纹不匹配。请恢复原始题集，包括题目、参考答案和元数据。"],
  ["Use the same dataset version, split, questions, choices and answers across runs.","请仅对比同一题集的运行文件，核对版本、划分、题目、选项和答案。"],
  ["Run names must be unique. Give each capture a different --name.","运行名重复。请为每组运行设置不同的 name，命令行可用 --name 指定。"],
  ["Runs must cover the same number of trials.","请确保每组运行对每题的试验次数一致。"],
  ["Preview exceeds 5,000 predictions or 8 MiB of expanded questions. Use model score.","预览超过 5,000 条回答或展开后的题目超过 8 MiB。请减少运行数量或用命令行 model score 评分。"]
]);
const scoreHints=new Map([
  ["Choice likelihood requires only multiple-choice questions.",t("「选项得分」只支持选择题。题集包含其他题型时，请改用「实际回答」。",
    "Option scores only work for multiple-choice questions. For mixed datasets, use Generated answers.")],
  ["Compare generated answers and conditional likelihoods in separate reports.",t("请将「实际回答」和「选项得分」分开导入和对比。",
    "Import generated answers and option scores separately.")],
  ["Raw choice likelihood uses a fixed prefix without generation settings.",t("请移除生成参数。「选项得分」只允许设置重复次数 repeats。",
    "Remove generation settings. Option scores only accept repeats.")],
  ["Unknown protocol. Import saved answers with model attach.",t("无法识别评分方式。请在「数据集与接入」中选择「实际回答」或「选项得分」后重新导入。",
    "Unknown scoring method. Open Datasets & scoring, choose Generated answers or Option scores and import again.")],
  ["Check the number of options and the total probability mass of option_logprobs.",t("请检查 option_logprobs。每个选项填一个不大于 0 的对数概率，换算成概率后总和不能超过 1。",
    "Check option_logprobs. Use one log probability per option, each at most 0. The probabilities must add up to at most 1.")]
]);
function importHint(message) {
  if (scoreHints.has(message)) return scoreHints.get(message);
  if (english) return message;
  const match=/^(Item|Prediction) (\d+): (.+)$/.exec(message);
  if (!match) return importHints.get(message) || message;
  const hint=importHints.get(match[1]+": "+match[3]);
  return hint ? "第 "+match[2]+(match[1]==="Item"?" 题，":" 条回答，")+hint : message;
}
async function api(path,body) {
  if (body && new TextEncoder().encode(body).length>2097152) throw Error(tooLarge);
  let response;
  try {
    response=await fetch(path,body===undefined ? {} :
      {method:"POST",headers:{"Content-Type":"application/json"},body});
  } catch {
    throw Error(t("无法连接本地工作台，请检查服务是否在运行。","Cannot reach the local workbench. Check that the server is running."));
  }
  if (response.status===413) throw Error(tooLarge);
  if (!response.ok) {
    const data=await response.json().catch(()=>({}));
    if (typeof data?.error==="string" && data.error.trim()) throw Error(importHint(data.error));
    throw Error(t("本地请求失败 · HTTP ","Local request failed · HTTP ")+response.status);
  }
  return response.text();
}
function download(text,name) {
  const a=node("a");
  a.href=URL.createObjectURL(new Blob([text],{type:"application/json"}));
  a.download=name;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function parseReport(raw) {
  if (!JSON.rawJSON) return JSON.parse(raw);
  return JSON.parse(raw,(key,value,context)=>
    typeof value==="number" && context.source!==String(value) ? JSON.rawJSON(context.source) : value);
}
function render(source,raw,origin) {
  report=parseReport(raw);
  const {dataset,runs}=report;
  $("numberNote").hidden=!!JSON.rawJSON;
  reference=new Map(runs[0].rows.map(row=>[rowKey(row),row]));
  $("origin").hidden=false;
  $("origin").textContent=origin==="file" ? t("本地导入","Imported") :
    origin==="input" ? t("命令行快照","CLI snapshot") : t("离线示例","Offline demo");
  if (choiceMode()) $("origin").append(t(" · 选项得分"," · Option scores"));
  $("caseHeading").textContent=choiceMode()?t("逐题选项对照","Option comparison"):t("逐题对照","Answer comparison");
  $("legend").replaceChildren(...statuses.map(key=>node("span",key,label(key))));
  $("dataset").textContent=[dataset.name,dataset.split,dataset.count+t(" 题",dataset.count===1?" question":" questions"),
    runs.length+t(" 组",runs.length===1?" run":" runs")].join(" · ");
  $("run").replaceChildren(...runs.map((run,i)=>new Option(run.name,String(i))));
  $("run").selectedIndex=runs.length>1 ? 1 : 0;
  $("runLabel").hidden=runs.length===1;
  $("group").replaceChildren(new Option(t("全部分类","All categories"),""),
    ...runs[0].groups.map(g=>new Option(g.name,g.name)));
  $("raw").onclick=()=>download(source,"model-runs.json");
  $("scores").onclick=()=>download(raw,"model-scores.json");
  const input=origin==="input";
  const path=input ? "/models?input=1" : "/models";
  const suffix=input ? "&lang=en" : "?lang=en";
  history.replaceState(null,"",path+(english?suffix:""));
  $("language").href=path+(english?"":suffix);
  imported=origin==="file";
  panel="overview";
  drawBoard();
  chooseRun();
  $("results").hidden=false;
}
async function sample() {
  const source=await api("/api/model/demo");
  const {dataset,runs}=parseReport(source);
  sampleInfo={id:"studio-mini",name:dataset.name,split:dataset.split,count:dataset.items.length,version:dataset.version};
  $("sampleRuns").onclick=()=>download(source,"studio-mini-runs.json");
  $("sampleSet").onclick=()=>download(JSON.stringify(dataset,null,2)+"\n","dataset.json");
  $("samplePredictions").replaceChildren(...runs.map((run,i)=>{
    const action=button(t("示例回答 ","Sample answers ")+(i+1)+" ↓",
      ()=>download(JSON.stringify(run.predictions,null,2)+"\n",run.name+".json"));
    action.title=run.name;
    action.type="button";
    return action;
  }));
  $("sampleRuns").disabled=$("sampleSet").disabled=false;
  return source;
}
function finishScore() {
  $("loading").hidden=$("attachBusy").hidden=true;
  $("attachFields").disabled=false;
  $("exportJSON").disabled=!report;
}
async function score(files,origin=files?"file":"demo") {
  const seq=++request;
  const attach=origin==="attach", warning=$(attach?"attachError":"error");
  const active=()=>seq===request && (!attach || $("guide").open);
  $("exportJSON").disabled=true;
  $("error").hidden=warning.hidden=true;
  $("loading").hidden=attach;
  $("attachBusy").hidden=!attach;
  $("attachFields").disabled=attach;
  try {
    let source;
    if (attach) {
      const body=await attachBody();
      if (!active()) return;
      source=await api("/api/model/attach"+lang,body);
    } else {
      source=files ? await readFiles(files) : origin==="input" ? await api("/input.json") : await sample();
    }
    if (!active()) return;
    const raw=await api("/api/model/preview"+lang,source);
    if (!active()) return;
    render(source,raw,attach?"file":origin);
    if (attach) {
      $("guide").close();
      $("attachForm").reset();
    }
  } catch (error) {
    if (active()) {
      warning.textContent=error.message;
      warning.hidden=false;
      if (attach) warning.focus();
    }
  } finally {
    if (seq===request) finishScore();
  }
}

async function guide() {
  attachHint();
  $("guide").showModal();
  const box=$("catalog");
  box.textContent=t("正在读取目录…","Loading catalog…");
  try {
    if (!sampleInfo) await sample();
    const catalog=JSON.parse(await api("/api/model/catalog"));
    if (!catalog.some(item=>item.id==="studio-mini")) catalog.unshift(sampleInfo);
    const select=node("select");
    select.setAttribute("aria-label",t("选择题集","Choose dataset"));
    for (const entry of catalog) select.append(new Option(entry.name,entry.id));
    const info=node("p"), command=node("pre");
    select.onchange=()=>{
      const item=catalog[select.selectedIndex];
      let source="";
      info.textContent=[item.split,item.count+t(" 题"," questions"),item.version,item.license,item.source].filter(Boolean).join(" · ");
      if (item.id!=="studio-mini") {
        if (item.download===false) {
          info.append(node("small","",t("请先按来源获取原始文件，将 PATH 替换为本地路径。",
            "Obtain the original source file and replace PATH with its local path.")));
          source=" --source PATH --limit 8 --seed 42";
        } else {
          info.append(node("small","",t("运行 --download 会联网下载完整源文件，也可替换为 --source 本地文件路径。",
            "--download fetches the entire source. For local data, use --source PATH instead.")));
          source=" --download --limit 8 --seed 42";
        }
      }
      command.textContent="python3 -m agent_eval model prepare "+item.id+source+" --output dataset.json";
    };
    select.onchange();
    box.replaceChildren(select,info,command);
  } catch (error) {
    box.textContent=error.message;
  }
}
let pplRequest=0;
async function perplexity(file) {
  const seq=++pplRequest, status=$("pplStatus");
  $("pplRaw").disabled=$("pplExport").disabled=true;
  status.textContent=t("本地计分中…","Scoring locally…");
  try {
    const source=file ? await readFiles([file]) : await api("/api/model/language-demo");
    if (seq!==pplRequest) return;
    const raw=await api("/api/model/ppl"+lang,source);
    if (seq!==pplRequest) return;
    const result=parseReport(raw);
    const rows=[result,...result.groups].map(r=>[r.name??t("合计","Total"),r.segments,display(r.tokens),
      ...[r.nll_nats,r.loss_nats,r.perplexity].map(value=>numeric(value).toFixed(4))]);
    $("likelihood").replaceChildren(
      table([t("分组","Group"),t("段数","Segments"),t("计分 token 数","Tokens"),t("总损失 (nats)","Total loss (nats)"),
        t("平均损失 (nats)","Mean loss (nats)"),t("困惑度 (PPL)","PPL")],rows,"ppl"),
      node("details","",node("summary","",t("模型、原文和分词方式","Model, text and tokenizer")),node("code","",result.model),
        node("code","","Tokenizer  "+result.tokenizer),node("code","","SHA-256  "+result.sha256),node("p","",result.context)));
    status.textContent=(file ? file.name : t("离线示例","Offline demo"))+" · "+result.model.split("@sha256:")[0];
    $("pplRaw").onclick=()=>download(source,"likelihood.json");
    $("pplExport").onclick=()=>download(raw,"perplexity.json");
    $("pplRaw").disabled=$("pplExport").disabled=false;
  } catch (error) {
    if (seq===pplRequest) {
      status.textContent=error.message;
      $("likelihood").replaceChildren();
    }
  }
}
$("openPpl").onclick=()=>{
  $("ppl").showModal();
  if ($("pplRaw").disabled) return perplexity();
};
$("pplDemo").onclick=()=>perplexity();
$("pplImport").onclick=()=>$("pplFile").click();
$("pplFile").onchange=event=>{
  const [file]=event.target.files;
  event.target.value="";
  if (file) return perplexity(file);
};
for (const tab of document.querySelectorAll("[data-panel]")) tab.onclick=()=>{
  panel=tab.dataset.panel;
  drawBoard();
};
$("run").onchange=()=>chooseRun(visible[selected] && rowKey(visible[selected]));
$("group").onchange=$("filter").onchange=$("search").oninput=()=>list();
$("picker").onchange=()=>showRow($("picker").selectedIndex);
function confirmClear(event) {
  if (!imported || event?.metaKey || event?.ctrlKey || event?.shiftKey || event?.altKey) return true;
  return confirm(t("继续会清除导入的预览。如需保留，请先通过「导出 JSON」下载原始运行文件。继续吗？",
    "Clear the imported preview? To keep it, cancel and use Export JSON to download the raw runs."));
}
$("language").onclick=confirmClear;
for (const link of document.querySelectorAll("header nav a")) link.onclick=confirmClear;
$("demo").onclick=()=>{if (confirmClear()) return score();};
$("connect").onclick=guide;
$("attachForm").onchange=attachHint;
$("attachForm").onsubmit=event=>{
  event.preventDefault();
  return score(null,"attach");
};
$("guide").onclose=()=>{
  if ($("attachFields").disabled) {
    request++;
    finishScore();
  }
};
$("exportJSON").onclick=()=>$("downloads").showModal();
$("upload").onclick=()=>$("files").click();
$("files").onchange=event=>{
  const files=Array.from(event.target.files);
  event.target.value="";
  if (files.length) return score(files);
};
score(null,params.get("input")==="1"?"input":"demo");
