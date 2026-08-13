#!/usr/bin/env python3
"""Direct2 patch-d5c: runLocalAgentInExtensionHost 入口处理 direct 请求（v3，name/id 分离）。

v3（2026-08 双供应商）：
  1. 剥离 direct/ 前缀 → requestedModel.modelId 变成模型条目 name（显示名，唯一）
     —— 扩展侧 d7b/d7g 的会话记忆按 name 键控，与这里保持一致；
  2. 用 window.__cd2EntryFor(name) 查模型条目（patch-d6 定义的共享 helper），
     把解析结果暂存到 window.__cd2Cur 供 d7a/d2 复用；
  3. 注入参数：
       {id:"__cd_direct",value:"1"}        → 扩展识别 direct 模型（patch-d5e）
       {id:"reasoning",value:默认档位}      → patch-d5e 映射 reasoning_effort
       {id:"__cd_provider",value:providerId} → patch-d2 据此取 endpoint + key
       {id:"__cd_model_id",value:真实id}    → 扩展 patch-d9e 写回 e.model 发上游
       {id:"__cd_prompt",value:模型prompt}  → 扩展 patch-d9e 注入系统提示
     默认档位：条目 defaultReasoning → 档位列表 medium → 第一个 → "medium"。
  4. 未命中条目（旧 id 兼容 / 配置外）兜底：provider="p1"、model_id=裸名、
     prompt="" —— 仍能路由到 p1 端点。

依赖：patch-d6（定义 window.__cd2EntryFor）。幂等: [CD2-STRIP]（区域自替换）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-STRIP]"
START = "async runLocalAgentInExtensionHost(e,t,n,i,r,s,o,a,c,l){"
MARK_TAG = "/*" + MARK + "*/"
END_STOCK = "const u=await this.getLocalAgentProviderConfig(i,l)"

# 注入体（不含尾部标记；标记由下方逻辑管理，避免吞掉 patch-d7a 的内容）
BODY = (
    'try{'
    'window.__cd2Cur=null;'
    'var __nm="";'
    'try{__nm=l&&l.requestedModel&&typeof l.requestedModel.modelId==="string"?l.requestedModel.modelId:""}catch(__s1){}'
    'if(__nm.indexOf("direct/")===0){'
    '__nm=__nm.slice(7);'
    'if(l.requestedModel)l.requestedModel.modelId=__nm;'
    'var __ent=null;'
    'try{__ent=window.__cd2EntryFor?window.__cd2EntryFor(__nm):null}catch(__s2){}'
    'window.__cd2Cur=__ent||null;'
    'var __pm=l.requestedModel&&l.requestedModel.parameters||(l.requestedModel.parameters=[]);'
    'var __f1=false,__f2=false,__f3=false,__f4=false,__f5=false,__i1=0;'
    'for(;__i1<__pm.length;__i1++){'
    'if(__pm[__i1]&&__pm[__i1].id==="__cd_direct")__f1=true;'
    'if(__pm[__i1]&&__pm[__i1].id==="reasoning")__f2=true;'
    'if(__pm[__i1]&&__pm[__i1].id==="__cd_provider")__f3=true;'
    'if(__pm[__i1]&&__pm[__i1].id==="__cd_prompt")__f4=true;'
    'if(__pm[__i1]&&__pm[__i1].id==="__cd_model_id")__f5=true}'
    'if(!__f1)__pm.push({id:"__cd_direct",value:"1"});'
    'if(!__f3)__pm.push({id:"__cd_provider",value:(__ent&&__ent.provider)||"p1"});'
    'if(!__f4)__pm.push({id:"__cd_prompt",value:(__ent&&__ent.prompt)||""});'
    'if(!__f5)__pm.push({id:"__cd_model_id",value:(__ent&&__ent.id)||__nm});'
    'if(!__f2){'
    'var __lv5=__ent&&Array.isArray(__ent.thinkingLevels)?__ent.thinkingLevels:null;'
    'var __mdr5=__ent&&__ent.defaultReasoning?__ent.defaultReasoning:null;'
    'var __lv5l=[];'
    'if(__lv5){for(var __z5=0;__z5<__lv5.length;__z5++)__lv5l.push(String(__lv5[__z5]).toLowerCase());}'
    'var __d5n="medium";'
    'if(__mdr5){__d5n=String(__mdr5).toLowerCase();}'
    'else if(__lv5l&&__lv5l.length){'
    'if(__lv5l.indexOf("enable")>=0||__lv5l.indexOf("on")>=0)__d5n="enable";'
    'else __d5n=__lv5l.indexOf("medium")>=0?"medium":__lv5l[0];}'
    'var __d5r="medium";'
    'if(__d5n==="off"||__d5n==="none")__d5r="none";'
    'else if(__d5n==="enable"||__d5n==="on")__d5r=__mdr5&&String(__mdr5).toLowerCase()!=="enable"&&String(__mdr5).toLowerCase()!=="on"&&String(__mdr5).toLowerCase()!=="off"&&String(__mdr5).toLowerCase()!=="none"?String(__mdr5).toLowerCase():"medium";'
    'else __d5r=__d5n;'
    '__pm.push({id:"reasoning",value:__d5r});'
    '}'
    '}'
    '}catch(__s2e){}'
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if src.count(START) != 1:
    print(f"[patch-d5c] ERROR: head {START} not found/unique ({src.count(START)})")
    sys.exit(1)

if MARK_TAG in src:
    # 已打补丁 → 只替换自己的区域 [head, MARK_TAG)，不碰 d7a 内容
    pe = src.find(MARK_TAG, src.find(START))
    if pe < 0:
        print("[patch-d5c] ERROR: marker not found after head")
        sys.exit(1)
    region = src[src.find(START):pe]
    new_region = START + BODY
    if region == new_region:
        print("[patch-d5c] already up-to-date, skip")
        sys.exit(0)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d5c"))
    src = src[:src.find(START)] + new_region + src[pe:]
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d5c] injection replaced v3 (name->entry, provider/model_id/prompt params)")
    sys.exit(0)

# 全新注入：区域 [head, d2 call)，末尾补 MARK_TAG 供 d7a 使用
pe = src.find(END_STOCK, src.find(START))
if pe < 0:
    print("[patch-d5c] ERROR: d2 call anchor not found after head")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d5c"))
src = src[:src.find(START)] + START + BODY + MARK_TAG + src[pe:]
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d5c] direct request normalized (name->entry, provider/model_id/prompt params) v3")
