"use strict";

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
  action(t("保存数据集","Save dataset"),sourceName+t(" · 保存所有组的全部用例，包括筛选后隐藏的用例。同名保存会新增版本。",
    " · Save all cases in every variant, including those hidden by filters. Reusing a name adds a version."),
    t("数据集名称","Dataset name"),datasetName,t("保存","Save"),async name=>{
    await api("/api/datasets",'{"name":'+JSON.stringify(name)+',"data":'+input+'}');
    if (experiment===source) datasetName=name;
    return "datasets";
  });
}
function startTask(id,title,defaultName) {
  action(t("发起评测任务","Start evaluation"),t("数据集 · ","Dataset · ")+title+
    t(" · 只给已有记录重新打分，不会运行智能体或调用模型。程序改了，请先运行新版，再导入新记录。",
      " · This rescores saved records without running the agent or calling a model. To test code changes, run the updated agent and import its new records."),
    t("任务名称","Run name"),defaultName,t("开始评测","Start"),async name=>{
    await api("/api/tasks",{name,dataset_id:id,lang:english?"en":"zh"});
    return "tasks";
  });
}
function showDatasets(items) {
  const host=$("sets");
  host.replaceChildren();
  if (!items.length) host.append(node("div","blank",
    node("h3","",t("暂无数据集","No datasets yet")),
    node("p","",t("点「导入 JSON」选择自己的测试记录，再点「保存数据集」。已有记录可直接点「保存全部用例」。",
      "Choose Import JSON to open your test records, then Save dataset. If records are already open, choose Save all cases."))));
  for (const item of items) {
    const path="/api/datasets/"+item.id;
    const title=item.name+" · v"+item.revision;
    const load=()=>api(path+"/input",undefined,true);
    const info=node("div","",node("h3","",item.name," ",tag("base","v"+item.revision)),
                    node("small","",when(item.created_at)+" · #"+item.id));
    host.append(node("article","record",info,actions(
      button(t("预览评分","Preview scores"),()=>score(load,title,{savedName:item.name})),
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
  return ()=>openReport(result,text,t("历史报告 #","Run #")+task.id+" · "+title,{savedName:task.dataset_name,comparable});
}
function showTasks(items) {
  const completed=items.filter(item=>item.status==="completed");
  $("compareRuns").hidden=completed.length<2;
  $("compareRuns").onclick=()=>compareRuns(completed);
  const host=$("history");
  const focused=document.activeElement;
  const focusedRow=focused?.parentElement?.id;
  const states=english ?
    {queued:"Queued",running:"Running",failed:"Failed",cancelled:"Cancelled",completed:"Report ready"} :
    {queued:"排队中",running:"运行中",failed:"执行失败",cancelled:"已取消",completed:"报告已生成"};
  host.replaceChildren();
  if (!items.length) host.append(node("div","blank",
    node("h3","",t("暂无任务","No runs yet")),
    node("p","",t("点「选择数据集」，再点「发起任务」。完成后回到这里查看报告。",
      "Choose Select dataset, then Start run. Return here to view the report when the run finishes."))));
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
// A comparison reads saved verdicts. No scoring or history writes.
function compareRuns(tasks) {
  clearTimeout(timer);
  const ticket=++request;
  const dialog=$("runPair"), submit=$("runCompare"), warning=$("pairWarning");
  const sides=[["baseTask","baseVariant"],["newTask","newVariant"]].map(ids=>ids.map($));
  const lang=english?"?lang=en":"";
  const current=()=>ticket===request && dialog.open;
  const error=text=>{warning.textContent=text;warning.hidden=!text;};
  const distinct=()=>sides[0][0].value!==sides[1][0].value;
  const failures=["",""];
  function refresh() {
    for (const [,variant] of sides) variant.title=variant.disabled?"":variant.value;
    submit.disabled=!distinct() || sides.some(([,variant])=>variant.disabled);
    error(distinct() ? failures.filter(Boolean).join(" · ") :
      t("请选择两个不同的任务。","Choose two different runs."));
  }
  dialog.onclose=()=>{if (page==="tasks" && ticket===request) navigate("tasks");};
  $("cancelPair").onclick=()=>dialog.close();
  error("");
  dialog.showModal();
  sides.forEach(([run,variant],idx)=>{
    run.disabled=false;
    run.replaceChildren(...tasks.map(item=>new Option(
      "#"+item.id+" · "+item.name,item.id)));
    run.value=String(tasks[1-idx].id);
    let requestNo=0;
    variant.onchange=refresh;
    run.onchange=async()=>{
      const id=run.value, seq=++requestNo;
      const task=tasks.find(item=>String(item.id)===id);
      run.title=task.name;
      $(idx?"newRevision":"baseRevision").textContent=task.dataset_name+" · v"+task.revision;
      failures[idx]="";
      variant.disabled=true;
      variant.replaceChildren(new Option(t("读取中…","Loading…"),""));
      refresh();
      try {
        const list=await api("/api/tasks/"+id+"/variants"+lang);
        if (!current() || seq!==requestNo) return;
        variant.replaceChildren(...list.map(({name,summary})=>new Option(
          name+" · "+summary.pass+"/"+summary.total,name)));
        variant.selectedIndex=list.length-1;
        variant.disabled=false;
        refresh();
      } catch (e) {
        if (!current() || seq!==requestNo) return;
        variant.replaceChildren(new Option(t("无可用配置","Unavailable"),""));
        failures[idx]="#"+id+" · "+e.message;
        refresh();
      }
    };
    run.onchange();
  });
  $("pairForm").onsubmit=async event=>{
    event.preventDefault();
    if (submit.disabled) return;
    const [baseline,candidate]=sides.map(([run,variant])=>({task_id:Number(run.value),variant:variant.value}));
    error("");
    submit.disabled=true;
    for (const [run,variant] of sides) run.disabled=variant.disabled=true;
    try {
      const raw=await api("/api/compare-tasks"+lang,{baseline,candidate},true);
      if (!current()) return;
      const title="#"+baseline.task_id+" → #"+candidate.task_id;
      openReport(raw,null,title,{original:raw});
      dialog.close();
    } catch (e) {
      if (!current()) return;
      for (const [run,variant] of sides) run.disabled=variant.disabled=false;
      refresh();
      error(e.message);
    }
  };
}
