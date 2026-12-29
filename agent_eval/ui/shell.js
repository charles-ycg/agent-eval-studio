"use strict";
(() => {
  const url = new URL(location.href);
  const en = url.searchParams.get("lang")==="en";
  const isModels = url.pathname==="/models";
  const byId = id=>document.getElementById(id);
  const nav = document.querySelector("#sidebar nav");
  const crumb=byId("crumb"), menu=byId("menu"), shade=byId("shade");
  const labels = new Map();
  const links = new Map();
  const more = document.createElement("details");
  const groups = [
    ["工作区","Workspace",[
      ["report","对比实验","Experiments","M5 4v16M19 4v16M2 8h6v4H2zM16 12h6v4h-6zM10 10h4M10 14h4"],
      ["traces","链路追踪","Traces","M4 4h5v5H4zM15 15h5v5h-5zM6.5 9v6a2.5 2.5 0 0 0 2.5 2.5h6M12 6.5h5a1 1 0 0 1 1 1v4"],
      ["overview","总览看板","Overview","M3 4h7v7H3zM14 4h7v4h-7zM3 15h7v5H3zM14 12h7v8h-7z"]
    ]],
    ["评测","Evaluation",[
      ["evaluations","评测中心","Evaluations","M5 7V5h14v15H5V7M9 3h6v4H9zM9 13l2 2 4-5"],
      ["datasets","数据集","Datasets","M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0M4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0"],
      ["tasks","任务历史","Run history","M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l4 2"]
    ]],
    ["更多工具","More tools",[
      ["models","基模评测","Models","M4 7 12 3l8 4v10l-8 4-8-4zM4 7l8 5 8-5M12 12v9"],
      ["annotation","人工标注","Annotation","M4 6h9M4 11h6M4 16h3M10 20l1-4 8-8 3 3-8 8z"],
      ["prompts","提示词管理","Prompts","M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-9l-5 3v-3a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M8 9h8M8 13h5"],
      ["playground","在线调试","Playground","M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M7 9l3 3-3 3M13 15h4"],
      ["settings","系统设置","Settings","M3 7h4M11 7h10M3 17h10M17 17h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0"]
    ],more]
  ];

  const narrow=matchMedia("(max-width: 1024px)");
  function revealCurrent() {
    const link=nav.querySelector("[aria-current]") || nav.querySelector("a");
    if (more.contains(link)) more.open=true;
    return link;
  }
  function drawer(open) {
    shade.hidden=!open;
    menu.setAttribute("aria-expanded",String(open));
    byId("sidebar").classList.toggle("visible",open);
    document.querySelector("main").inert=open;
    document.querySelector(".bar").inert=open;
    if (open) revealCurrent().focus();
  }
  menu.onclick=()=>drawer(true);
  shade.onclick=()=>{drawer(false); menu.focus();};
  document.addEventListener("keydown",e=>{
    if (e.key==="Escape" && !shade.hidden) shade.click();
  });
  narrow.addEventListener("change",()=>drawer(false));

  for (const [zh,english,items,container=nav] of groups) {
    const group = en ? english : zh;
    const heading = document.createElement(container===more?"summary":"span");
    heading.textContent=group;
    container.append(heading);
    for (const [view,cn,us,path] of items) {
      const label = en ? us : cn;
      const link = byId(view+"Link") || document.createElement("a");
      const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
      const line = document.createElementNS(svg.namespaceURI,"path");
      svg.setAttribute("viewBox","0 0 24 24");
      svg.setAttribute("aria-hidden","true");
      line.setAttribute("d",path);
      svg.append(line);
      link.replaceChildren(svg,label);
      const target = new URL(view==="models"?"/models":"/",url.origin);
      if (view!=="models") target.searchParams.set("view",view);
      if (en) target.searchParams.set("lang","en");
      link.href=target.href;
      if (!isModels && view!=="models") {
        link.onclick=e=>{
          if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
          e.preventDefault();
          navigate(view);
        };
      }
      container.append(link);
      labels.set(view,[group,label]);
      links.set(view,link);
    }
  }
  nav.append(more);

  function activate(view,library) {
    const [group,label]=labels.get(view);
    const parent=document.createElement("span");
    parent.textContent=group;
    crumb.replaceChildren(parent,label);
    document.title=label+" · Agent Eval Studio";
    for (const [key,link] of links) {
      if (key===view) link.setAttribute("aria-current","page");
      else link.removeAttribute("aria-current");
    }
    revealCurrent();
    if (!shade.hidden) {
      drawer(false);
      menu.focus({preventScroll:true});
    }
    if (isModels) return;
    const next=new URL(location.href);
    if (view==="report") next.searchParams.delete("view");
    else next.searchParams.set("view",view);
    if (view==="datasets" && library && library!=="custom") next.searchParams.set("library",library);
    else next.searchParams.delete("library");
    if (location.href!==next.href) {
      if (next.searchParams.get("view")!==new URL(location.href).searchParams.get("view")) window.scrollTo(0,0);
      history.replaceState(null,"",next.href);
    }
    setLanguageLink(next);
  }
  const desired=url.searchParams.get("view");
  window.StudioShell={activate,initialView:links.has(desired) && desired!=="models"?desired:"report"};
  if (isModels) activate("models");
})();
