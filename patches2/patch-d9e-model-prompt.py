#!/usr/bin/env python3
"""Direct2 patch-d9e: 扩展请求体 —— 真实模型 id 写回 + 模型级 prompt 注入系统提示。

背景（v3 双供应商，name/id 分离）：
  renderer patch-d5c 已把 requestedModel.modelId 从 direct/<name> 剥成 **name**
  （显示名，扩展侧 d7b 的会话记忆按 name 键控），真实模型 id 与 prompt 通过参数
  __cd_model_id / __cd_prompt 传下来。本 patch 在 Ume 请求体改写器里（patch-d7b
  之后、patch-d5e reasoning 处理器之前）：
    1. e.model = __cd_model_id（真实模型 id 发上游，上游只认真实 id）
    2. 找到第一条 role:"system" 消息，把模型 prompt 追加到其内容末尾
       （无 system 消息则 unshift 一条）；去重：已含 prompt 文本则跳过
    3. 会话记忆 globalThis.__cdModelInfo[name]={id,prompt}：工具轮（agent loop
       内部重建、参数为空）请求按 name 继续应用 id + prompt（否则转存重建的
       system 消息会丢失自定义 prompt）
    4. 消费掉 __cd_prompt / __cd_model_id / __cd_provider 参数
  prompt 只追加到请求体 system 消息，不修改会话存储；官方模型不受影响。

锚点：/*[CD2-REASON]*/（patch-d5e 产物，全局唯一）。插入点放在该标记**之后**
（即 d5e reasoning 处理器之前、d7b 之后）——若放在之前会破坏 d7b 的区域自替换
幂等性（d7b 会把该区域整体换掉）。幂等: [CD2-MODELPROMPT]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-MODELPROMPT]"
ANCHOR = "/*[CD2-REASON]*/"

INJECT = (
    "/*" + MARK + "*/(function(){try{"
    'var __pi=null,__mi=null;'
    'if(n&&Array.isArray(n)){for(var __i3=0;__i3<n.length;__i3++){'
    'if(n[__i3]&&n[__i3].id==="__cd_prompt")__pi=String(n[__i3].value||"");'
    'else if(n[__i3]&&n[__i3].id==="__cd_model_id")__mi=String(n[__i3].value||"");}}'
    'var __mname=(e&&e.model)||"";'
    'var __mem=null;'
    'if(__mname){try{var __mp=(typeof globalThis!=="undefined")?globalThis.__cdModelInfo:null;'
    'if(__mp&&__mp[__mname])__mem=__mp[__mname]}catch(__me){}}'
    'if(__mi&&__mname){try{var __mp2=(typeof globalThis!=="undefined")?(globalThis.__cdModelInfo=globalThis.__cdModelInfo||{}):null;'
    'if(__mp2)__mp2[__mname]={id:__mi,prompt:__pi||""}}catch(__me2){}}'
    'var __realid=__mi||(__mem&&__mem.id)||"";'
    'var __prompt=__pi||(__mem&&__mem.prompt)||"";'
    'if(__realid&&e&&typeof e.model==="string"){e.model=__realid;}'
    'if(__prompt&&e){'
    'var __msgs3=(e&&Array.isArray(e.messages))?e.messages:((e&&Array.isArray(e.input))?e.input:null);'
    'if(__msgs3){'
    'var __applied=false;'
    'for(var __si2=0;__si2<__msgs3.length&&!__applied;__si2++){'
    'var __sm2=__msgs3[__si2];'
    'if(__sm2&&__sm2.role==="system"){'
    'if(typeof __sm2.content==="string"){if(__sm2.content.indexOf(__prompt)<0){__sm2.content=__sm2.content+("\\n\\n"+__prompt)}__applied=true;}'
    'else if(Array.isArray(__sm2.content)){var __already=false;'
    'for(var __sp=0;__sp<__sm2.content.length;__sp++){var __pp2=__sm2.content[__sp];'
    'if(__pp2&&__pp2.type==="text"&&typeof __pp2.text==="string"&&__pp2.text.indexOf(__prompt)>=0){__already=true;break}}'
    'if(!__already)__sm2.content.push({type:"text",text:__prompt});__applied=true;}'
    '}'
    '}'
    'if(!__applied){__msgs3.unshift({role:"system",content:__prompt});}'
    '}'
    '}'
    'if(n&&Array.isArray(n)){for(var __r3=n.length-1;__r3>=0;__r3--){'
    'if(n[__r3]&&(n[__r3].id==="__cd_prompt"||n[__r3].id==="__cd_model_id"||n[__r3].id==="__cd_provider"))n.splice(__r3,1);}}'
    "}catch(__pe9){}})();\n"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d9e] already applied, skip")
    sys.exit(0)
if src.count(ANCHOR) != 1:
    print(f"[patch-d9e] ERROR: anchor {ANCHOR} not unique ({src.count(ANCHOR)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d9e"))
src = src.replace(ANCHOR, ANCHOR + INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d9e] model id write-back + system prompt injection applied")
