#!/usr/bin/env python3
"""Direct2 patch-d6: Settings > Models 页顶部注入"Cursor Direct 2"区块。

内容（v3，2026-08 双供应商；v3.1 扩充到 5 个 Key）：
  - 启用直连开关（原生 switch）
  - 五个 API Key 输入框（Key 1 ~ Key 5，password）：
      分别存 localStorage "cd-direct-api-key-1" ~ "cd-direct-api-key-5"；
      provider 条目的 key 字段写 key1..key5 决定用哪个；key1 兼容旧
      "cd-direct-api-key"（迁移）
  - 配置 JSON 输入框（providers + models 两块，见 README，保存即生效）
  - 保存按钮（校验 JSON -> 写 localStorage "cd-direct-config" -> 触发 __cdSyncModels）

配置结构（v3）：
  {
    "providers": [ { "id":"p1", "endpoint":"...", "key":"key1" }, ... ],
    "models": [
      { "name":"显示名(唯一)", "id":"真实模型id", "provider":"p1",
        "contextWindow":N, "thinkingLevels":[], "defaultReasoning":"high",
        "textOnly":true, "prompt":"注入系统提示" }, ...
    ],
    "defaultModel": "<model name>",
    "defaultVisionModel": "<model name>"
  }
  旧格式（顶层 endpoint/models）自动迁移为单供应商 providers[0]="p1"。

共享运行时 helper（供 patch-d1/d2/d4/d5c/d7a/d10 使用，均在渲染进程）：
  window.__cd2Cfg()          规范化配置 {providers,models,defaultModel,defaultVisionModel}
  window.__cd2EntryFor(mid)  按 name（或兼容旧 id）查模型条目
  window.__cd2ProviderById(id) 按 id 查 provider

CSP 约束：文档禁用 innerHTML，全部 createElement/textContent。
配置只存渲染进程 localStorage，不依赖任何后台服务。

幂等: [CD2-PAGE]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-PAGE]"

# Cursor 原生 stylex hash 类名（从原生 Settings > Models 页 DOM 抓取）
C = {
    "section": "ui-section ui-78zum5 ui-dt5ytf ui-1qjc9v5 ui-kh2ocl ui-ehausa",
    "sectionBody": "ui-section__body ui-78zum5 ui-dt5ytf ui-kh2ocl",
    "card": "glass-78zum5 glass-dt5ytf glass-kh2ocl glass-7giv3 glass-4pepcl glass-1ciwos8",
    "fieldset": "ui-field-group ui-78zum5 ui-dt5ytf ui-kh2ocl ui-c342km ui-ng3xce ui-dj266r ui-at24cr ui-1lziwak ui-14z9mp ui-exx8yu ui-18d9i69 ui-1c1uobl ui-yri2b ui-euugli",
    "entry": "ui-field-group__entry ui-1n2onr6 ui-78zum5 ui-15wvsb0 ui-kh2ocl ui-6s0dn4 ui-1q0g3np ui-izasmx ui-uva3ol ui-1cpjm7i ui-1hmns74 ui-1y3wzot ui-fwd2i3 ui-mha93p ui-y80zi5 ui-rbyuox ui-1oo1iut ui-wnzw61 ui-12l0p4g glass-z9dl7a glass-19tmk5i glass-sag5q8 glass-zjhap9 glass-ozqiw3 glass-1v2ro7d",
    "label": "ui-field-group__entry-label ui-78zum5 ui-6s0dn4 ui-1a02dak ui-11twubx ui-dj266r ui-1yf7rl7 ui-at24cr ui-j3b58b ui-11wthnw ui-1ja60sm ui-20ajya ui-1wd3ewq ui-b3r6kr ui-lyipyv ui-22etoq ui-10ueqvk ui-1o76240 ui-1g7ydqe ui-14an19i ui-1mnqwsj ui-mgizof ui-1ne2am5 ui-7dy7a6",
    "trailing": "ui-field-group__entry-trailing ui-78zum5 ui-6s0dn4 ui-ehausa ui-1q0g3np ui-kh2ocl ui-7x7zpb ui-13a6bvl ui-iehvah ui-1mc8uqw ui-3psx0u ui-18i7x6g ui-sqxlxn ui-14atkfc ui-zhp38u ui-16wfzk1 ui-1s8ub08 ui-13cilym ui-1cft9am",
    "sectionTitle": "ui-section__title ui-1wm8ruf ui-spwq11 ui-19aaqeu ui-dj266r ui-1yf7rl7 ui-at24cr ui-j3b58b ui-20ajya ui-13faqbe ui-1mzt3pk ui-22etoq ui-10ueqvk ui-1o76240 ui-1v7ayvf ui-15mbce5 ui-1dmxcwy ui-14pue8q ui-1ne2am5 ui-7dy7a6",
    "desc": "glass-dj266r glass-1yf7rl7 glass-at24cr glass-j3b58b glass-19aaqeu glass-4z9k3i glass-20ajya glass-d4r4e8",
    "switch": "ui-3nfvp2 ui-6s0dn4 ui-l56j7k ui-1c4vz4f ui-2lah0s ui-dl72j9 ui-xymvpz ui-1n2onr6 ui-1k57tk5 ui-1t137rt ui-ggy1nq ui-1cpjm7i ui-1hmns74 ui-1lc8iih ui-2hztxu ui-1ypdohk ui--default-marker",
    "switchTrack": "ui-1n2onr6 ui-3nfvp2 ui-6s0dn4 ui-9f619 ui-2lah0s ui-1i4c3av ui-1k57tk5 ui-x510wv ui-1t137rt ui-15veape ui-1uczgqu ui-1whe2fk ui-1wfwxd8 ui-1edn9mt ui-1hc1fzr ui-vlaemc ui-59yu97 ui-1jnhqrh ui-15406qy ui-7pq1vu ui-6ekqhr ui-1td3qas ui-1a6rlst ui-9pb0k7 ui-1g3p0vo",
    "switchThumb": "ui-10l6tqk ui-np7j22 ui-it89om ui-121ilyj ui-1plog1 ui-bryuvx ui-kkvxwt ui-11xpdln ui-1bqoo3p ui-sagj69 ui-1tkypeg",
    "btnSecondary": "ui-button ui-9f619 ui-3nfvp2 ui-6s0dn4 ui-l56j7k ui-jb2p0i ui-20ajya ui-uxw1ft ui-mkeg23 ui-1y0btm7 ui-9r1u3d ui-e9wtb7 ui-1gwrc9l ui-y7d307 ui-1luhpj5 ui-14iu9ww ui-s16ggv ui-nywj2b ui-hqa6pe ui-e032zu ui-1j06k8m ui-qalphj ui-qcpbnv ui-ub8mre ui-alrmhx ui-1zbqel ui-1w2jsj1 ui-dwlvx9 ui-1389b1p ui-13ie2ji ui-1w18epr ui-1ypdohk ui-1j1ks5o ui-87ps6o ui-ggy1nq ui-1k57tk5 ui-784prv ui-1t137rt ui-9v5kkp ui-1wfwxd8 ui-7s97pk ui-1uczgqu ui-1725o6r ui-1hc1fzr ui-1szrgyu ui-67bb7w ui-7gqb9v ui-2b8uid ui-vmahel ui-lh3980 ui-elcf9h ui-g74ub2 ui-rtw4ju ui-sb1tfo ui-gl2jp8 ui-qfdz8i ui-1ccstgr ui-fvdr79 ui-2krxs4 ui-sagj69 ui-6ekqhr ui-1e94bgo ui-exx8yu ui-17v7654 ui-18d9i69 ui-1lfpczk ui-1043rbw ui-11twubx ui-11wthnw ui-1ja60sm ui-vu1jfw ui--default-marker",
}

UI_JS = r"""(function(){
var CFG_KEY="cd-direct-config";
var KEY_SLOTS=5;              /* API Key 输入框数量（key1..key5） */
var LEGACY_KEY="cd-direct-api-key";
var ENABLE_KEY="cd-direct-enabled";
var REDIR_KEY="cd-direct-redirect";
var DEFAULT_CFG={
  providers:[{id:"p1",endpoint:"https://opencode.ai/zen/go/v1",key:"key1"}],
  models:[
    {name:"DeepSeek V4 Flash",id:"deepseek-v4-flash",provider:"p1",contextWindow:272000,thinkingLevels:["low","high","max"],defaultReasoning:"high",textOnly:true},
    {name:"MIMO 2.5",id:"mimo-v2.5",provider:"p1",contextWindow:272000,thinkingLevels:["low","medium","high"]}
  ],
  defaultModel:"DeepSeek V4 Flash",
  defaultVisionModel:"MIMO 2.5"
};
/* ---------- 配置规范化（providers/models 两块；旧单供应商格式自动迁移） ---------- */
function normCfg(c){
  if(!c||typeof c!=="object")return null;
  var provs=Array.isArray(c.providers)?c.providers:null;
  if(!provs||!provs.length){
    if(!Array.isArray(c.models)||!c.models.length)return null;
    provs=[{id:"p1",endpoint:c.endpoint||"",key:"key1"}];
  }
  for(var i=0;i<provs.length;i++){
    var p=provs[i];
    if(!p||typeof p!=="object"){provs.splice(i,1);i--;continue;}
    if(!p.id)p.id="p"+(i+1);
    if(!p.key)p.key="key1";
  }
  if(!provs.length)return null;
  var models=[];
  for(var j=0;j<(Array.isArray(c.models)?c.models:[]).length;j++){
    var m=c.models[j];
    if(typeof m==="string")m={id:m};
    if(!m||typeof m!=="object"||Array.isArray(m))continue;
    var name=String(m.name||m.id||"").replace(/^\s+|\s+$/g,"")||("model"+(j+1));
    var id=String(m.id||name).replace(/^\s+|\s+$/g,"")||name;
    var prov=m.provider||provs[0].id;
    var hasProv=false;
    for(var k=0;k<provs.length;k++){if(provs[k].id===prov){hasProv=true;break}}
    if(!hasProv)prov=provs[0].id;
    var entry={name:name,id:id,provider:prov};
    if(typeof m.contextWindow==="number"&&m.contextWindow>0)entry.contextWindow=m.contextWindow;
    if(Array.isArray(m.thinkingLevels)&&m.thinkingLevels.length)entry.thinkingLevels=m.thinkingLevels;
    if(m.defaultReasoning)entry.defaultReasoning=String(m.defaultReasoning);
    if(m.textOnly===true)entry.textOnly=true;
    if(typeof m.prompt==="string"&&String(m.prompt).replace(/^\s+|\s+$/g,""))entry.prompt=m.prompt;
    models.push(entry);
  }
  if(!models.length)return null;
  var dm=String(c.defaultModel||"").replace(/^\s+|\s+$/g,"")||models[0].name;
  var dvm=String(c.defaultVisionModel||"").replace(/^\s+|\s+$/g,"")||"";
  if(!dvm){for(var v=0;v<models.length;v++){if(!models[v].textOnly){dvm=models[v].name;break}}}
  if(!dvm)dvm=models[0].name;
  return {providers:provs,models:models,defaultModel:dm,defaultVisionModel:dvm};
}
function readCfgRaw(){try{return JSON.parse(localStorage.getItem(CFG_KEY)||"null")}catch(e){return null}}
function loadCfg(){var c=readCfgRaw();return c&&typeof c==="object"?c:null}
function getCfg(){return normCfg(loadCfg())||JSON.parse(JSON.stringify(DEFAULT_CFG))}
function saveCfg(c){try{localStorage.setItem(CFG_KEY,JSON.stringify(c))}catch(e){}}
/* 共享 helper（供 patch-d1/d2/d4/d5c/d7a/d10 使用） */
window.__cd2Cfg=function(){try{return normCfg(readCfgRaw())}catch(e){return null}};
window.__cd2EntryFor=function(mid){
  try{
    var c=normCfg(readCfgRaw());
    if(!c||!mid)return null;
    var s=String(mid).replace(/^direct\//,"");
    for(var i=0;i<c.models.length;i++){if(c.models[i].name===s||c.models[i].id===s)return c.models[i]}
    return null;
  }catch(e){return null}
};
window.__cd2ProviderById=function(id){
  try{
    var c=normCfg(readCfgRaw());
    if(!c||!id)return null;
    for(var i=0;i<c.providers.length;i++){if(c.providers[i].id===id)return c.providers[i]}
    return null;
  }catch(e){return null}
};
function getApiKey(slot){
  try{
    var k=localStorage.getItem("cd-direct-api-key-"+slot);
    if(slot===1&&(!k||!k.length))k=localStorage.getItem(LEGACY_KEY);
    if(k&&k.length)return k;
    if(slot===1){var c=loadCfg();return(c&&c.apiKey)||""}
    return "";
  }catch(e){return ""}
}
function saveApiKey(slot,k){try{localStorage.setItem("cd-direct-api-key-"+slot,k||"")}catch(e){}}
function getRedirect(){try{return localStorage.getItem(REDIR_KEY)==="1"}catch(e){return false}}
function saveRedirect(v){try{localStorage.setItem(REDIR_KEY,v?"1":"0")}catch(e){}}
function getEnabled(){try{return localStorage.getItem(ENABLE_KEY)==="1"}catch(e){return false}}
function saveEnabled(v){try{localStorage.setItem(ENABLE_KEY,v?"1":"0")}catch(e){}}
window.__cdDirectEnabled=function(){try{return getEnabled()}catch(e){return false}};
window.__cdDirectCfg=getCfg;
/* ---------- DOM helper（CSP 禁 innerHTML） ---------- */
function el(tag,props,children){
  var n=document.createElement(tag);
  if(props)for(var k in props){
    var v=props[k];
    if(v===undefined||v===null)continue;
    if(k==="style")n.style.cssText=v;
    else if(k==="class")n.className=v;
    else if(k==="text")n.textContent=v;
    else if(k==="onclick")n.addEventListener("click",v);
    else if(k==="onchange")n.addEventListener("change",v);
    else n.setAttribute(k,v);
  }
  if(children)for(var i=0;i<children.length;i++){if(children[i]!=null)n.appendChild(children[i]);}
  return n;
}
function makeSwitch(checked,onChange){
  var sw=el("span",{role:"switch",tabindex:"0","aria-checked":checked?"true":"false",class:C.switch,
    style:"display:flex;align-items:center;justify-content:center;width:32px;height:20px;cursor:pointer;"});
  var track=el("span",{class:C.switchTrack});
  var thumb=el("span",{class:C.switchThumb});
  track.appendChild(thumb);sw.appendChild(track);
  function paint(){
    var on=sw.getAttribute("aria-checked")==="true";
    track.style.cssText="display:flex;align-items:center;width:32px;height:20px;border-radius:9999px;"+
      "background:"+(on?"var(--cd2-sw-on,#00854c)":"var(--cd2-sw-off,rgba(20,20,20,0.14))")+";transition:background-color 0.15s;";
    // thumb 保留 stylex 的 position:absolute;left:2px;width:16px —— 与原生一致：
    //   on  → translateX(12px) → 右缘 2+12+16=30px（距 track 右缘 2px 间隙）
    //   off → translateX(0)    → 左缘 2px（距左 2px、右 14px）
    thumb.style.cssText="width:16px;height:16px;border-radius:50%;background:#ffffff;box-shadow:0 1px 2px rgba(0,0,0,0.25);"+
      "transform:"+(on?"translateX(12px)":"translateX(0px)")+";transition:transform 0.2s ease;";
  }
  sw.addEventListener("click",function(){
    var nv=sw.getAttribute("aria-checked")!=="true";
    sw.setAttribute("aria-checked",nv?"true":"false");
    paint();
    onChange&&onChange(nv);
  });
  sw.addEventListener("keydown",function(ev){if(ev.key===" "||ev.key==="Enter"){ev.preventDefault();sw.click();}});
  paint();
  return sw;
}
function entry(label,trailing,opts){
  var e=el("div",{class:C.entry});
  if(label!=null){
    if(typeof label==="object")e.appendChild(label);
    else{
      var lab=el("div",{class:C.label,text:label,
        style:"flex:0 1 210px;min-width:120px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px;font-weight:400;color:var(--vscode-foreground,#141414);"});
      if(opts&&opts.title)lab.title=opts.title;
      if(opts&&opts.desc){
        // label + description 纵向堆叠，参考原生 entry（label 深色 + desc 灰色 13px）
        // label 原本 flex:0 1 210px 用于行布局（宽度）；放入 column 后必须改掉，
        // 否则 210px 会被当作高度 → entry 被撑开 → switch 掉到中间。
        lab.style.flex="0 0 auto";
        lab.style.width="100%";
        lab.style.whiteSpace="normal";
        var col=el("div",{style:"flex:1 1 360px;min-width:200px;display:flex;flex-direction:column;gap:1px;"});
        col.appendChild(lab);
        col.appendChild(el("p",{class:C.desc,text:opts.desc,
          style:"margin:0;font-size:13px;font-weight:400;line-height:18px;"+
            "color:var(--vscode-descriptionForeground,rgba(20,20,20,0.74));white-space:normal;"}));
        e.appendChild(col);
      } else {
        if(opts&&opts.alignTop){lab.style.alignSelf="flex-start";lab.style.marginTop="2px";}
        e.appendChild(lab);
      }
    }
  }
  if(trailing!=null){
    var ts="flex:1 1 0%;min-width:0;width:auto;max-width:none;display:flex;align-items:center;gap:10px;";
    if(opts&&opts.alignTop)ts+="align-self:flex-start;";
    if(opts&&opts.right)ts+="justify-content:flex-end;";
    e.appendChild(el("div",{class:C.trailing,style:ts},[trailing]));
  }
  return e;
}
function keyInput(id,val){
  var ki=el("input",{id:id,type:"password",class:"monaco-inputbox",value:val,
    style:"width:100%;box-sizing:border-box;padding:8px;border-radius:4px;"+
      "font-family:var(--vscode-editor-font-family,monospace);font-size:12px;line-height:1.5;"+
      "background:var(--vscode-input-background,#ffffff);color:var(--vscode-input-foreground,#333333);"+
      "border:1px solid var(--vscode-input-border,#cccccc);outline:none"});
  ki.setAttribute("spellcheck","false");
  return ki;
}
/* ---------- 区块 ---------- */
var BAR_ID="cursor-direct2-bar";
function buildBar(){
  var cfg=getCfg();
  var sec=el("section",{class:C.section,
    style:"padding-top:32px;"});sec.id=BAR_ID;
  var body=el("div",{class:C.sectionBody});
  var head=el("div",{class:C.sectionBody,
    style:"display:flex;flex-direction:column;gap:4px;padding:0 8px;margin:0 0 8px;"});
  var card=el("div",{class:C.card});
  var fs=el("fieldset",{class:C.fieldset});
  head.appendChild(el("h2",{class:C.sectionTitle,text:"Cursor Direct 2",
    style:"margin:0;font-size:17px;font-weight:500;line-height:21px;"+
      "color:var(--vscode-foreground,#141414)"}));
  head.appendChild(el("p",{class:C.desc,text:"direct/ 开头的模型直连你自己的 OpenAI 兼容端点。JSON 里 providers/models 两块：provider 的 key 字段指定用哪个密钥（key1~key5）；模型可配 name（显示名）/ id（真实模型号）/ prompt（注入系统提示）。保存即生效。",
    style:"margin:0;font-size:13px;font-weight:400;line-height:18px;color:var(--vscode-foreground,#141414)"}));
  body.appendChild(head);
  var en=makeSwitch(getEnabled(),function(on){
    saveEnabled(on);
    try{window.__cdSyncModels&&window.__cdSyncModels()}catch(e){}
    updateBar();
  });
  en.id="cd2-enabled";
  fs.appendChild(entry("启用直连",en,{right:true,title:"开启后 direct/ 开头的模型直连自定义端点"}));
  var rd=makeSwitch(getRedirect(),function(on){
    saveRedirect(on);
    updateBar();
  });
  rd.id="cd2-redirect";
  fs.appendChild(entry("重定向Cursor模型",rd,{right:true,
    desc:"开启后选择非 direct/ 模型时会自动改用默认模型"}));
  for(var __ks=1;__ks<=KEY_SLOTS;__ks++){
    var ki=keyInput("cd2-apikey"+__ks,getApiKey(__ks));
    fs.appendChild(entry("API Key "+__ks,ki,{title:"provider 的 key 字段写 key"+__ks+" 时使用此密钥"+(__ks===1?"（兼容旧 cd-direct-api-key）":"")}));
  }
  var ta=el("textarea",{id:"cd2-json",class:"monaco-inputbox",
    style:"width:100%;box-sizing:border-box;min-height:220px;resize:vertical;padding:8px;border-radius:4px;"+
      "font-family:var(--vscode-editor-font-family,monospace);font-size:12px;line-height:1.5;"+
      "background:var(--vscode-input-background,#ffffff);color:var(--vscode-input-foreground,#333333);"+
      "border:1px solid var(--vscode-input-border,#cccccc);outline:none"});
  ta.value=JSON.stringify(cfg,null,2);
  ta.setAttribute("spellcheck","false");
  fs.appendChild(entry("配置 JSON",ta,{alignTop:true,title:"格式见 README，保存即生效"}));
  var btns=el("div",{style:"display:flex;gap:10px;align-items:center;margin-top:8px"});
  var btn=el("button",{type:"button",class:C.btnSecondary,text:"保存配置",onclick:onSave,
    style:"display:inline-flex;align-items:center;justify-content:center;gap:6px;"+
      "background:var(--vscode-button-background,#2778c1);color:var(--vscode-button-foreground,#ffffff);"+
      "border:none;border-radius:4px;padding:6px 14px;height:28px;font-size:13px;cursor:pointer;"+
      "font-family:inherit;font-weight:500;"});
  btn.addEventListener("mouseenter",function(){btn.style.background="var(--vscode-button-hoverBackground,#246aab)"});
  btn.addEventListener("mouseleave",function(){btn.style.background="var(--vscode-button-background,#2778c1)"});
  btns.appendChild(el("span",{id:"cd2-status",class:C.desc}));
  btns.appendChild(btn);
  fs.appendChild(entry(el("div",{style:"flex:0 1 210px;min-width:120px"}),btns));
  card.appendChild(fs);body.appendChild(card);sec.appendChild(body);
  return sec;
}
function onSave(){
  var ta=document.getElementById("cd2-json");
  var st=document.getElementById("cd2-status");
  var set=function(msg){if(st)st.textContent=msg;};
  var raw=ta?ta.value:"";
  if(!raw.replace(/^\s+|\s+$/g,"")){
    saveCfg(JSON.parse(JSON.stringify(DEFAULT_CFG)));
    try{window.__cdSyncModels&&window.__cdSyncModels()}catch(e){}
    if(ta)ta.value=JSON.stringify(JSON.parse(JSON.stringify(DEFAULT_CFG)),null,2);
    set("\u2713 \u5df2\u6062\u590d\u9ed8\u8ba4\u914d\u7f6e");
    setTimeout(function(){set("")},2500);
    return;
  }
  var parsed=null;
  try{parsed=JSON.parse(raw)}catch(e){}
  if(!parsed||typeof parsed!=="object"||Array.isArray(parsed)){set("\u2717 JSON \u89e3\u6790\u5931\u8d25");return}
  var provs=Array.isArray(parsed.providers)?parsed.providers:null;
  if(!provs||!provs.length){
    // 兼容旧单供应商格式：顶层 endpoint + models → 迁移为 provider p1
    if(parsed.endpoint&&Array.isArray(parsed.models)&&parsed.models.length){
      provs=[{id:"p1",endpoint:parsed.endpoint,key:"key1"}];
    }else{set("\u2717 providers \u5fc5\u987b\u662f\u975e\u7a7a\u6570\u7ec4");return}
  }
  for(var pi=0;pi<provs.length;pi++){
    var pv=provs[pi];
    if(!pv||typeof pv!=="object"){set("\u2717 providers["+pi+"] \u4e0d\u662f\u5bf9\u8c61");return}
    if(!pv.id||typeof pv.id!=="string"||!String(pv.id).replace(/^\s+|\s+$/g,"")){set("\u2717 providers["+pi+"] \u7f3a\u5c11 id");return}
    if(!pv.endpoint||String(pv.endpoint).indexOf("http")!==0){set("\u2717 providers["+pi+"] endpoint \u5fc5\u987b\u662f http(s) \u5730\u5740");return}
    if(pv.key&&!/^key([1-9][0-9]*)$/.test(String(pv.key))){set("\u2717 providers["+pi+"] key \u53ea\u80fd\u662f key1~keyN");return}
    if(pv.key&&parseInt(String(pv.key).slice(3),10)>KEY_SLOTS){set("\u2717 providers["+pi+"] key \u8d85\u51fa\u9762\u677f\u53ef\u914d\u7f6e\u8303\u56f4 (key1~key"+KEY_SLOTS+")");return}
  }
  for(var ua=0;ua<provs.length;ua++)for(var ub=ua+1;ub<provs.length;ub++){
    if(provs[ua].id===provs[ub].id){set("\u2717 provider id \u91cd\u590d: "+provs[ua].id);return}
  }
  if(!Array.isArray(parsed.models)||!parsed.models.length){set("\u2717 models \u5fc5\u987b\u662f\u975e\u7a7a\u6570\u7ec4");return}
  for(var mi=0;mi<parsed.models.length;mi++){
    var mm=parsed.models[mi];
    if(typeof mm==="string")mm={id:mm};
    if(!mm||typeof mm!=="object"){set("\u2717 models["+mi+"] \u4e0d\u662f\u5bf9\u8c61");return}
    if(!String(mm.name||mm.id||"").replace(/^\s+|\s+$/g,"")){set("\u2717 models["+mi+"] \u7f3a\u5c11 name/id");return}
    if(mm.provider){
      var hp=false;for(var hk=0;hk<provs.length;hk++){if(provs[hk].id===mm.provider){hp=true;break}}
      if(!hp){set("\u2717 models["+mi+"] provider \u4e0d\u5b58\u5728: "+mm.provider);return}
    }
    if(mm.thinkingLevels&&!Array.isArray(mm.thinkingLevels)){set("\u2717 models["+mi+"] thinkingLevels \u5fc5\u987b\u662f\u6570\u7ec4");return}
  }
  var nkAny=false;
  for(var __ks2=1;__ks2<=KEY_SLOTS;__ks2++){
    var ki=document.getElementById("cd2-apikey"+__ks2);
    var nk=ki?ki.value:"";
    if(nk){saveApiKey(__ks2,nk);nkAny=true;}
  }
  if(!nkAny&&parsed.apiKey){saveApiKey(1,parsed.apiKey);set("\u2713 \u65e7 JSON \u91cc\u7684 apiKey \u5df2\u8fc1\u79fb\u5230 Key 1");}
  var c=normCfg(parsed);
  if(!c){set("\u2717 \u914d\u7f6e\u89e3\u6790\u540e\u4e3a\u7a7a");return}
  saveCfg(c);
  try{window.__cdSyncModels&&window.__cdSyncModels()}catch(e){}
  set("\u2713 \u5df2\u4fdd\u5b58");
  setTimeout(function(){set("")},2500);
}
function updateBar(){
  var bar=document.getElementById(BAR_ID);
  if(bar){var nb=buildBar();bar.parentNode.replaceChild(nb,bar);}
}
/* ---------- keep-alive watcher ---------- */
var last=0;
function tick(){
  var now=Date.now();if(now-last<500)return;last=now;
  try{
    var pane=document.querySelector(".cursor-settings-pane-content-inner");
    if(!pane)return;
    var ow=document.querySelector(".cursor-settings-pane-outer-wrapper");
    if(ow)ow.style.overflow="hidden";
    var h=pane.querySelector("h1");
    var isModels=h&&(h.textContent||"").trim()==="Models";
    var bar=pane.querySelector("#"+BAR_ID);
    if(isModels&&!bar){pane.insertBefore(buildBar(),pane.firstChild);}
    else if(!isModels&&bar){bar.remove();}
  }catch(e){}
}
function boot(){
  if(!document.body){setTimeout(boot,200);return;}
  try{
    var mo=new MutationObserver(function(){tick()});
    mo.observe(document.body,{childList:true,subtree:true});
  }catch(e){}
  tick();
}
boot();
})();/*CD2-PAGE-v1*//*[CD2-PAGE]*/"""


def _norm(s):
    return "".join(c for c in s if not c.isspace())


def expand_classes(js):
    # 先长后短，避免 sectionBody/section 前缀误伤
    keys = sorted(C, key=len, reverse=True)
    for k in keys:
        js = js.replace("C." + k, '"' + C[k] + '"')
    return js


UI_JS = expand_classes(UI_JS)
UI_HEAD = "(function(){\nvar CFG_KEY"
UI_MARK = "/*" + MARK + "*/"


def patch_file(path, backup_dir=None):
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    if MARK in src:
        # 已打过旧版 → 自升级：UI_JS 前置在文件最前，区域 [0, MARK 末尾) 整体替换
        pe = src.find(UI_MARK)
        if pe < 0 or not src.startswith(UI_HEAD):
            print(f"[patch-d6] ERROR: cannot locate old UI region (pe={pe})")
            return False
        region = src[: pe + len(UI_MARK)]
        if region == UI_JS:
            print(f"[patch-d6] already up-to-date, skipping {path}")
            return False
        if backup_dir:
            os.makedirs(backup_dir, exist_ok=True)
            shutil.copy2(path, os.path.join(backup_dir, "workbench.desktop.main.js.pre-d6"))
        src = UI_JS + src[pe + len(UI_MARK):]
        with open(path, "w", encoding="utf-8") as f:
            f.write(src)
        print("[patch-d6] UI upgraded to v3 (dual-provider panel)")
        return True
    if backup_dir:
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(backup_dir, "workbench.desktop.main.js.pre-d6"))
    # 前置注入（IIFE 先于 bundle 其余代码执行，定义 __cdDirectEnabled 等）
    src = UI_JS + src
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    print("[patch-d6] Cursor Direct 2 settings UI injected (Models tab, dual-provider v3)")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: patch-d6 <path-to-workbench.desktop.main.js> [backup-dir]")
        sys.exit(1)
    backup = sys.argv[2] if len(sys.argv) > 2 else None
    sys.exit(0 if patch_file(sys.argv[1], backup) else 2)
