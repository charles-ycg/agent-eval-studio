"use strict";
(() => {
  const storageKey="agent-eval-studio.prompts.v1";
  const apiPath="/api/playground"+(english?"?lang=en":"");
  const sessionHeader="X-Playground-Session";
  const sample={
    system:t("你负责工单分流。只回答「退款」或「物流」。",
      "Route a support ticket. Reply with only Refund or Shipping."),
    prompt:t("快递三天没有更新，帮我查一下。","My package hasn't moved for three days. Can you check?")
  };
  let library, playground, pending;

  const field=(tag,id,props={})=>Object.assign(node(tag),{id,autocomplete:"off",spellcheck:false},props);
  const label=(name,control)=>node("label","lab-field",name,control);
  const heading=(title,...controls)=>node("div","intro",node("h1","",title),actions(...controls));
  const row=(...items)=>node("div","lab-row",...items);
  const sheet=(...items)=>node("div","panel lab-sheet",...items);
  function notice() {
    const el=node("p","dim");
    el.setAttribute("role","status");
    return el;
  }
  function message(el,text,style="dim") {
    el.className=style;
    el.textContent=text;
  }
  function copyButton(label,text,status) {
    return button(label,async()=>{
      const content=text();
      if (!content) return;
      try {
        await navigator.clipboard.writeText(content);
        message(status,t("已复制","Copied"),"good");
      } catch {
        message(status,t("无法访问剪贴板，请选中文字手动复制。","Clipboard unavailable. Select the text and copy manually."),"bad");
      }
    });
  }
  function editor(prefix) {
    const system=field("textarea",prefix+"-system",{rows:2,placeholder:t("指定角色或回答格式","Set a role or response format")});
    const prompt=field("textarea",prefix+"-prompt",{rows:6,placeholder:t("输入问题或任务","Enter a question or task")});
    const fields=node("div","lab-fields",label(t("系统指令（可选）","System instructions (optional)"),system),
      label(t("用户消息","User message"),prompt));
    return {fields,system,prompt,
      value:()=>({system:system.value,prompt:prompt.value}),
      load(draft) {
        system.value=draft?.system??"";
        prompt.value=draft?.prompt??"";
      }
    };
  }
  const discard=()=>confirm(t("替换当前未保存的草稿？","Replace the unsaved draft?"));
  const same=(a,b)=>a.system===b.system && a.prompt===b.prompt;
  function protectOnLeave(needsWarning) {
    window.addEventListener("beforeunload",event=>{
      if (!needsWarning()) return;
      event.preventDefault();
      event.returnValue=true;
    });
  }

  function makeLibrary() {
    const edit=editor("lib"), name=field("input","lib-name",{maxLength:80,placeholder:t("例如，工单分流","e.g. Ticket routing")});
    const status=notice(), list=node("div","lab-list");
    const versions=field("select","lib-version");
    versions.setAttribute("aria-label",t("历史版本","Version history"));
    const restore=button(t("恢复到草稿","Restore draft"),()=>{
      if (dirty() && !discard()) return;
      edit.load(selected.versions[Number(versions.value)]);
      name.value=selected.name;
      message(status,t("已载入旧版本。保存后将新增版本。","Restored in the editor. Save to create a new version."));
    });
    const history=actions(versions,restore,button(t("删除","Delete"),remove));
    const save=button(t("保存版本","Save version"),saveVersion,"primary");
    const tryIt=button(t("进入在线调试","Open in Playground"),()=>{
      if (!edit.prompt.value.trim()) {
        if (!save.disabled) message(status,t("请先填写用户消息。","Enter a user message first."),"bad");
        return edit.prompt.focus();
      }
      navigate("playground",edit.value());
    });
    const newPrompt=button(t("新建提示词","New prompt"),()=>choose(null));
    const preview=button(t("填入示例","Use example"),()=>choose(null,sample));
    let entries=[], snapshot, selected=null;
    versions.onchange=()=>{restore.disabled=Number(versions.value)===selected.versions.length-1;};
    name.oninput=edit.fields.oninput=()=>{if (!save.disabled) message(status,"");};
    $("prompts").replaceChildren(heading(t("提示词库","Prompts"),newPrompt),
      node("div","lab-library",sheet(row(node("h2","",t("已保存","Saved")),preview),list),
        sheet(row(node("h2","",t("编辑提示词","Edit prompt")),history),
          label(t("名称","Name"),name),edit.fields,
          node("small","",t("仅在此浏览器、此站点明文保存。同名会新增版本，请先移除密钥和敏感信息。",
            "Stored as plain text in this browser for this site. Reuse a name to add a version. Remove secrets first.")),
          row(actions(save,tryIt),status))));

    const dirty=()=>name.value!==(selected?.name??"") ||
      !same(edit.value(),selected?.versions.at(-1)??{system:"",prompt:""});
    protectOnLeave(dirty);
    function choose(item,draft,force=false) {
      if (!force && dirty() && !discard()) return;
      selected=item;
      name.value=item?.name??"";
      edit.load(draft??item?.versions.at(-1));
      history.hidden=!item;
      versions.replaceChildren();
      if (item) {
        item.versions.forEach((_,i)=>versions.append(new Option("v"+(i+1),String(i))));
        versions.value=String(item.versions.length-1);
        versions.onchange();
      }
      if (!save.disabled) message(status,"");
      list.replaceChildren();
      for (const entry of entries) {
        const pick=button(node("span","",entry.name),()=>choose(entry),"lab-pick");
        pick.append(node("small","","v"+entry.versions.length));
        pick.setAttribute("aria-pressed",String(entry===item));
        list.append(pick);
      }
      if (!entries.length) list.append(node("p","dim",t("保存后可在这里恢复历史版本。","Save a prompt to browse its versions here.")));
    }
    function persist(next) {
      try {
        if (localStorage.getItem(storageKey)!==snapshot) {
          message(status,t("其他页面已修改提示词库。请复制草稿后刷新页面。",
            "The library changed elsewhere. Copy your draft and reload before saving."),"bad");
          return false;
        }
        const value=next.length?JSON.stringify(next):null;
        if (value===null) localStorage.removeItem(storageKey);
        else localStorage.setItem(storageKey,value);
        snapshot=value;
        entries=next;
        return true;
      } catch {
        message(status,t("写入失败，请检查浏览器存储权限和剩余空间。","Write failed. Check browser storage permissions and space."),"bad");
        return false;
      }
    }
    function saveVersion() {
      const key=name.value.trim(), draft=edit.value();
      if (!key || !draft.prompt.trim()) {
        message(status,t("请填写名称和用户消息。","Enter a name and a user message."),"bad");
        return (!key?name:edit.prompt).focus();
      }
      const existing=entries.find(item=>item.name===key);
      if (existing && same(draft,existing.versions.at(-1)))
        return message(status,t("与最新版本相同，未重复保存。","Already the latest version."));
      if (existing && existing!==selected && !confirm(t("同名提示词已存在，新增一个版本？","Add a version to the existing prompt with this name?"))) return;
      const item={name:key,versions:[...(existing?.versions??[]),draft]};
      if (!persist([item,...entries.filter(entry=>entry!==existing)])) return;
      choose(item,null,true);
      message(status,t("已保存到此浏览器 · v","Saved in this browser · v")+item.versions.length,"good");
    }
    function remove() {
      if (!confirm(t("删除「"+selected.name+"」的所有版本及当前草稿？","Delete all versions of “"+selected.name+"” and the current draft?"))) return;
      if (persist(entries.filter(entry=>entry!==selected))) {
        choose(null,null,true);
        message(status,t("已删除","Deleted"));
      }
    }
    try {
      snapshot=localStorage.getItem(storageKey);
      const data=JSON.parse(snapshot??"[]");
      if (!Array.isArray(data) || !data.every(item=>typeof item?.name==="string" && item.name.trim()===item.name && item.name &&
          Array.isArray(item.versions) && item.versions.length &&
          item.versions.every(v=>typeof v?.system==="string" && typeof v.prompt==="string" && v.prompt.trim())) ||
          new Set(data.map(item=>item.name)).size!==data.length) throw Error();
      entries=data;
    } catch {
      save.disabled=true;
      message(status,t("无法读取本地提示词库，已停用保存。仍可编辑并调试。","Cannot read local prompts. Saving is disabled. You can still edit and try a draft."),"bad");
    }
    choose(null);
    return seed=>{if (seed && !same(edit.value(),seed)) choose(null,seed);};
  }

  async function connection(container,ready) {
    const {signal}=pending=new AbortController();
    container.replaceChildren(node("span","tag",t("读取配置中…","Checking settings…")));
    try {
      const response=await fetch(apiPath,{signal,cache:"no-store",redirect:"error"});
      const data=await response.json();
      if (signal.aborted) return;
      if (!response.ok || typeof data?.enabled!=="boolean") throw Error();
      if (!data.enabled) {
        container.replaceChildren(node("span","tag",t("离线预览","Offline preview")),
          node("span","dim",t("未启用模型调用","Model calls disabled")));
        ready?.(null);
        return;
      }
      const session=response.headers.get(sessionHeader);
      if (!session || ![data.model,data.host,data.protocol].every(v=>typeof v==="string" && v.trim())) throw Error();
      const title=[data.model,data.host,data.protocol].join(" · ");
      container.replaceChildren(node("span","tag pass",t("已启用","Enabled")),node("strong","",title));
      ready?.({title,protocol:data.protocol,session});
    } catch {
      if (!signal.aborted) container.replaceChildren(node("span","tag failed",t("无法读取服务配置","Settings unavailable")),
        button(t("重试","Retry"),()=>connection(container,ready)));
    }
  }

  function makePlayground() {
    const edit=editor("lab"), target=row(), feedback=notice(), copied=notice();
    const limit=field("input","lab-limit",{type:"number",min:1,max:512,value:"256"});
    const temperature=field("input","lab-temperature",{type:"number",min:0,max:2,step:"any",placeholder:t("默认","Default")});
    const topP=field("input","lab-top-p",{type:"number",min:0,max:1,step:"any",placeholder:t("默认","Default")});
    const inputs=[edit.system,edit.prompt,limit,temperature,topP];
    const preview=node("pre","lab-code"), answer=node("div","lab-answer");
    answer.setAttribute("aria-live","polite");
    const copy=copyButton(t("复制 JSON","Copy JSON"),()=>preview.textContent,copied);
    const send=button(t("发送一次","Send once"),run,"primary");
    send.id="lab-send";
    const cancel=button(t("停止等待","Stop waiting"),()=>{
      submission.abort();
      waiting(false);
      message(feedback,t("已停止等待，模型仍可能处理请求并计费。","Stopped waiting. The model may still process and bill the request."));
    });
    const configure=button(t("配置模型","Configure model"),()=>navigate("settings"));
    const use=button(t("填入示例","Use example"),()=>load(sample));
    const save=button(t("转到提示词库","Edit in Prompts"),()=>navigate("prompts",edit.value()));
    let destination, replyTo, submission, busy=false;
    protectOnLeave(()=>busy);
    $("playground").replaceChildren(heading(t("在线调试","Playground"),target,configure),
      node("div","lab-grid",sheet(row(node("h2","",t("单轮输入","Single turn")),use),
        edit.fields,node("div","lab-params",label(t("输出上限","Max tokens"),limit),label("Temperature",temperature),label("Top P",topP)),
        node("small","",t("输出上限为 1–512 tokens。发送前请移除敏感信息，调用可能计费。",
          "Limit output to 1–512 tokens. Remove sensitive data before sending. Calls may cost money.")),
        actions(send,cancel,save),feedback),
      sheet(answer,row(node("h2","",t("请求预览","Request preview")),copy),preview,copied,
        node("small","",t("预览与复制均在本地完成。只有确认发送后，模型才会收到消息。","Preview and copy stay in your browser. Only a confirmed send contacts the model.")))));

    function payload() {
      const {system,prompt}=edit.value();
      const body={prompt,max_tokens:Number(limit.value)};
      if (system.trim()) body.system=system;
      if (temperature.value) body.temperature=Number(temperature.value);
      if (topP.value) body.top_p=Number(topP.value);
      return body;
    }
    // Count Unicode code points like the server without expanding an oversized paste.
    const exceeds=(text,max)=>text.length>2*max || (text.length>max && [...text].length>max);
    function issue(data) {
      if (exceeds(data.system??"",2048) || exceeds(data.prompt,4096))
        return t("系统指令最多 2048 字，用户消息最多 4096 字。","Use up to 2,048 characters for system and 4,096 for user.");
      if (!Number.isInteger(data.max_tokens) || data.max_tokens<1 || data.max_tokens>512)
        return t("输出上限需为 1–512 的整数。","Max tokens must be an integer from 1 to 512.");
      const anthropic=destination?.protocol==="anthropic";
      if (temperature.validity.badInput || (data.temperature!==undefined &&
          !(data.temperature>=0 && data.temperature<=(anthropic?1:2))))
        return "Temperature · 0–"+(anthropic?1:2);
      if (topP.validity.badInput || (data.top_p!==undefined && !(data.top_p>0 && data.top_p<=1)))
        return "0 < Top P ≤ 1";
      if (anthropic && data.temperature!==undefined && data.top_p!==undefined)
        return t("Anthropic 只能设置 Temperature 或 Top P 其中一项。","For Anthropic, choose either Temperature or Top P.");
      return "";
    }
    function updatePreview(keepReply=false) {
      const data=payload(), error=issue(data);
      if (!keepReply || error) {
        answer.replaceChildren();
        replyTo=null;
      }
      copied.textContent="";
      if (!replyTo) message(feedback,error,"bad");
      send.disabled=busy || !destination || !!error || !data.prompt.trim();
      copy.disabled=!!error || !data.prompt.trim();
      preview.textContent=error?t("请先修正输入。","Check your inputs."):
        !data.prompt.trim()?t("输入用户消息以预览请求。","Enter a user message to preview the request."):JSON.stringify(data,null,2);
    }
    function waiting(value) {
      busy=value;
      cancel.hidden=!value;
      send.hidden=value;
      for (const el of [...inputs,use,save]) el.disabled=value;
    }
    function load(seed) {
      if (!seed || same(edit.value(),seed)) return;
      if (busy) {
        if (!confirm(t("停止等待并替换当前输入？已发送的请求仍可能计费。",
          "Stop waiting and replace this draft? The pending request may still be billed."))) return;
        submission.abort();
        waiting(false);
      } else if ((edit.prompt.value || edit.system.value) && !discard()) {
        return;
      }
      edit.load(seed);
      limit.value="256";
      temperature.value=topP.value="";
      updatePreview();
    }
    for (const input of inputs) input.oninput=()=>updatePreview();

    async function run() {
      const data=payload();
      if (!destination || busy || !data.prompt.trim() || issue(data)) return;
      if (!confirm(destination.title+"\n"+t("向此目标发送一次当前消息和系统指令？可能会产生费用。",
        "Send this message and system instructions once to this destination? Charges may apply."))) return;
      const {signal}=submission=new AbortController();
      waiting(true);
      replyTo=null;
      answer.replaceChildren();
      message(feedback,t("等待模型回复…","Waiting for reply…"));
      try {
        const response=await fetch(apiPath,{signal,method:"POST",redirect:"error",
          headers:{"Content-Type":"application/json",[sessionHeader]:destination.session},
          body:JSON.stringify({...data,confirm:true})});
        const result=await response.json();
        if (signal.aborted) return;
        if (response.status===403) {
          destination=null;
          send.disabled=true;
          target.replaceChildren(node("span","tag failed",t("需重新确认目标","Reconfirm destination")),
            button(t("刷新配置","Reload settings"),()=>start()));
          message(feedback,t("刷新配置后请重新核对目标。草稿已保留。","Reload settings and review the destination. Your draft is intact."),"bad");
          return;
        }
        if (!response.ok && typeof result?.error==="string") {
          message(feedback,result.error,"bad");
          return;
        }
        const usage=result?.usage;
        if (!response.ok || typeof result?.text!=="string" || usage?.model_calls!==1 || !Number.isFinite(usage.duration_ms)) throw Error();
        const stats=[t("1 次调用","1 call"),usage.duration_ms+" ms",
          t("输入 tokens ","Input tokens ")+(usage.input_tokens??"—"),t("输出 tokens ","Output tokens ")+(usage.output_tokens??"—")];
        replyTo=destination;
        answer.replaceChildren(row(node("h2","",t("模型回复","Model reply")),copyButton(t("复制回复","Copy reply"),()=>result.text,copied)),
          node("p","lab-text",result.text),node("small","",stats.join(" · ")));
        message(feedback,t("已收到回复","Reply received"),"good");
      } catch {
        if (!signal.aborted) message(feedback,t("未收到有效回复。请检查服务状态，调用仍可能计费。",
          "No valid reply. Check the server. The call may still be billed."),"bad");
      } finally {
        if (!signal.aborted) waiting(false);
      }
    }
    function start(seed) {
      load(seed);
      if (busy) return;
      destination=null;
      waiting(false);
      temperature.max=2;
      updatePreview(true);
      connection(target,value=>{
        destination=value;
        temperature.max=value?.protocol==="anthropic"?1:2;
        updatePreview(replyTo && replyTo.session===value?.session && replyTo.title===value.title);
      });
    }
    return start;
  }

  function settings() {
    const target=row(), status=notice();
    const command=[
      "EVAL_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions \\",
      "EVAL_MODEL_NAME=llama3.2:1b EVAL_MODEL_PROTOCOL=openai EVAL_MODEL_KEY='' \\",
      "python3 -m agent_eval serve --playground --db :memory:"+(english?" --lang en":"")
    ].join("\n");
    $("settings").replaceChildren(heading(t("系统设置","Settings"),
      button(t("进入在线调试","Open Playground"),()=>navigate("playground"),"primary")),
      node("div","lab-settings",sheet(row(node("h2","",t("模型连接","Model connection")),
        button(t("刷新状态","Refresh status"),()=>{pending.abort();connection(target);})),target,
        node("p","dim",t("显示服务启动配置，不会发起探测请求。更改目标需重启服务。",
          "Shows server configuration without a model call. Restart the server to change the destination."))),
        sheet(row(node("h2","",t("启用本机模型","Enable a local model")),copyButton(t("复制命令","Copy command"),()=>command,status)),
          node("p","dim",t("先启动装有 llama3.2:1b 的 Ollama。停止旧工作台后，在源码根目录运行。",
            "Start Ollama with llama3.2:1b installed. Stop the workbench and run this from the source root.")),
          node("pre","lab-code",command),status,
          node("small","",t("远程服务请使用完整 HTTPS 地址，通过环境变量注入 EVAL_MODEL_KEY。工作台不自动读取 .env。",
            "For hosted models, use a full HTTPS endpoint and inject EVAL_MODEL_KEY at runtime. Studio does not load .env files."))),
        sheet(row(node("h2","",t("界面语言","Language")),button(t("切换到 English","切换到中文"),()=>$("language").click())),
          node("p","dim",t("切换语言会重新加载页面，请先保存草稿。","Switching languages reloads the page. Save drafts first.")))));
    connection(target);
  }

  window.StudioLab={open(view,seed) {
    pending?.abort();
    if (typeof seed==="string") seed={system:"",prompt:seed};
    if (view==="prompts") (library??=makeLibrary())(seed);
    if (view==="playground") (playground??=makePlayground())(seed);
    if (view==="settings") settings();
  }};
})();
