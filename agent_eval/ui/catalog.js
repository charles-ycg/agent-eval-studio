(() => {
  "use strict";

  let request=0;

  function sourceLink(href,label) {
    const url=new URL(href);
    if (url.protocol!=="https:" || url.username || url.password) throw Error();
    const link=node("a","",label || url.hostname);
    link.href=url.href;
    link.target="_blank";
    link.rel="noopener noreferrer";
    return link;
  }

  function benchmark(item) {
    // The dataset ID appears in a command users can paste into a shell.
    if (typeof item.id!=="string" || !/^[a-z0-9][a-z0-9-]*$/.test(item.id)) throw Error();
    const local=item.download!==true || item.id==="ceval-val";
    const command="python3 -m agent_eval model prepare "+item.id+(local?" --source PATH":" --download")+
      " --limit 8 --seed 42 --output "+item.id+".json";
    const copy=button(t("复制命令","Copy command"),async()=>{
      try {
        await navigator.clipboard.writeText(command);
        copy.textContent=t("已复制","Copied");
      } catch {
        copy.textContent=t("请手动复制","Copy manually");
      }
    });
    const hint=local ? t("从来源链接获取原始 ZIP，将 PATH 替换为本地文件路径，无需解压。",
      "Save the original ZIP from the source link. Replace PATH with its local path without extracting it.") :
      t("运行命令会联网获取完整原文件。已有本地文件时，可将 --download 换成 --source PATH。",
        "Running this command downloads the full file. For a local copy, replace --download with --source PATH.");
    return node("details","",
      node("summary","catalog-benchmark",node("strong","",item.name),
        node("span","",item.split+" · "+item.count.toLocaleString("en-US")+t(" 题"," questions")),
        node("span","",local?t("仅本地导入","Local file only"):t("按需下载","On demand"))),
      node("div","catalog-detail",
        node("p","",hint),
        node("div","catalog-command",node("code","",command),copy),
        node("small","",t("来源 · ","Source · "),sourceLink(item.source)," · ",item.license,
          " · ",item.bytes.toLocaleString("en-US")," B"),
        node("small","",t("版本 · ","Revision · "),node("code","",item.version)),
        node("small","","SHA-256 · ",node("code","",item.sha256))));
  }

  function question(item,creative) {
    const row=node("details","",node("summary","catalog-question",node("code","",item.id),
      node("span","catalog-prompt",item.prompt),
      node("small","",creative?item.category:item.category+" · "+item.metric)));
    const detail=node("div","catalog-detail");
    if (creative) {
      detail.append(node("strong","",t("人工评分要点","Human review criteria")),
        node("ul","",...item.rubric.map(point=>node("li","",point))),
        node("div","catalog-actions",
          node("small","",t("灵感来源 · ","Inspiration · "),sourceLink(item.source.url,item.source.title)),
          button(t("带到在线调试","Open in playground"),()=>navigate("playground",item.prompt))));
    } else {
      if (item.choices) {
        const choices=node("ol","",...item.choices.map(choice=>node("li","",choice)));
        choices.type="A";
        detail.append(choices);
      }
      const answer=item.metric==="json"?JSON.stringify(item.answer):item.answer;
      detail.append(node("p","",node("strong","",t("标准答案 · ","Answer key · ")),node("code","",answer)));
    }
    row.append(detail);
    return row;
  }

  function library(section,raw) {
    const data=JSON.parse(raw);
    const isPublic=section==="public", creative=section==="creative";
    const entries=isPublic?data:data.items;
    if (!Array.isArray(entries)) throw Error();
    if (!entries.length) return node("p","blank",t("暂无条目","No entries yet"));
    const text=isPublic ? t(" 个公开题库 · 复制命令到终端运行，校验原文件并抽取 8 题，不调用模型。",
      " benchmarks · Run a command in your terminal to verify the file and sample 8 questions without calling a model.") :
      creative ? t(" 道开放题 · 展开查看人工评分要点。点「带到在线调试」只会填入题目，不会自动发送。",
        " prompts · Expand a prompt to see the review criteria. Opening it in the playground fills it in without sending it.") :
        t(" 道开发回归题 · 点题目查看标准答案，或下载整套题。"," regression questions · Select a question to see its answer or download the full set.");
    const head=node("div","catalog-actions",node("p","",entries.length+text));
    if (!isPublic) {
      const filename=creative?"creative-prompts.json":"cli-regression.json";
      head.append(button(t("下载 JSON","Download JSON"),()=>download(raw,filename),"primary"));
    }
    const rows=entries.map(item=>isPublic?benchmark(item):question(item,creative));
    rows[0].open=true;
    const panel=node("div","panel catalog-list",head,...rows);
    if (!isPublic) panel.append(node("small","catalog-source",
      [data.source,data.name,"v"+data.version,data.license].filter(Boolean).join(" · ")));
    return panel;
  }

  async function open(section) {
    const current=++request;
    if (!["public","regression","creative"].includes(section)) return;
    const host=$("catalogBody");
    const loading=node("p","blank",t("正在读取题库…","Loading datasets…"));
    loading.setAttribute("role","status");
    host.replaceChildren(loading);
    const active=()=>current===request && host.firstChild===loading;
    try {
      const raw=await api(section==="public"?"/api/model/catalog":"/api/library/"+section,undefined,true);
      if (active()) host.replaceChildren(library(section,raw));
    } catch {
      if (!active()) return;
      loading.setAttribute("role","alert");
      loading.replaceChildren(t("题库加载失败。","Could not load datasets. "),button(t("重试","Retry"),()=>open(section)));
    }
  }

  window.StudioCatalog={open};
})();
