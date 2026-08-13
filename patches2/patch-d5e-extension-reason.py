#!/usr/bin/env python3
"""Direct2 patch-d5e: 扩展请求体改写器 —— direct 模型 reasoning 多档位映射。

背景（patch-d5b 死代码根因）：
  cursor-agent-exec 的 Ume fetch 改写器内部有一个 reasoning 处理器：
      function(e,t,n,r,o,s=!1){const i=从参数找 reasoning/effort/thought_level 取值;
        if(void 0===i)return; ... }
  它只认识 `reasoning`/`effort`/`thought_level` 三个参数 id，且值 "none" 会被
  当成 undefined 提前 return；对未知模型（direct/*）`I()`/`v()` 匹配不到，
  反而会 delete e.reasoning_effort。旧 patch-d5b 注入点在 early-return 之后，
  所以永远不执行（死代码）。

本 patch 在处理器【开头】注入 direct 分支：
  1. 只在参数列表带 __cd_direct 标记（renderer patch-d5c 注入）时生效——不影响官方模型；
  2. 读 `reasoning` 参数值（none/low/medium/high/xhigh/minimal/max）直接写
     e.reasoning_effort；
  3. 写完后把 reasoning 与 __cd_direct 从参数列表移除 → 原生逻辑 i=undefined
     → early-return → 不再覆盖我们的设置（"none" 也由此生效，因为不走原生的
     "none→undefined" 提前退出）。

幂等: [CD2-REASON]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-REASON]"
# 内部 reasoning 处理器开头（全局唯一）
ANCHOR = "function(e,t,n,r,o,s=!1){const i=function(e)"
INJECT = (
    "function(e,t,n,r,o,s=!1){"
    "/*" + MARK + "*/(function(){try{"
    'if(!(n||[]).some(function(__x){return __x&&__x.id==="__cd_direct"}))return;'
    'var __p=null;for(var __i2=0;__i2<n.length;__i2++){if(n[__i2]&&n[__i2].id==="reasoning"){__p=n[__i2];break}}'
    'if(!__p)return;'
    'var __v=String(__p.value);'
    'if(__v==="none"||__v==="minimal"||__v==="low"||__v==="medium"||__v==="high"||__v==="xhigh"||__v==="max"){'
    'if(__v==="none"){e.reasoning_effort="none";delete e.reasoning;delete e.thinking}'
    'else{e.reasoning_effort=__v;delete e.reasoning;delete e.thinking}'
    'for(var __j2=n.length-1;__j2>=0;__j2--){if(n[__j2]&&(n[__j2].id==="reasoning"||n[__j2].id==="__cd_direct"))n.splice(__j2,1)}'
    'try{console.log("[CD2-REASON] direct reasoning_effort="+e.reasoning_effort+" model="+(e.model||""));'
    'var __cdp2=(typeof process!=="undefined"&&process.env)?((process.env.APPDATA||(process.env.HOME+"/Library/Application Support"))+"/CursorDirect2"):"",'
    '__cdf2=__cdp2?__cdp2+"/cd2-reason.log":"";'
    'if(__cdf2){var __fs2=(typeof process!=="undefined"&&process.getBuiltinModule)?process.getBuiltinModule("fs"):null;'
    'if(__fs2){try{__fs2.appendFileSync(__cdf2,new Date().toISOString()+" reasoning_effort="+e.reasoning_effort+" model="+(e.model||"")+"\\n")}catch(__f9){}}}'
    '}catch(__l2){}'
    "}"  # 关大 if（不能删！）
    "}catch(__e2){}})();"  # } 关外层 try + catch{ + } 关catch体 + } 关IIFE函数体 + ()调用 + ;
    "const i=function(e)"  # 补回锚点后半段（锚点含 const i=function(e），替换时不能吃掉）
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d5e] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d5e] ERROR: reasoning handler anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d5e] ERROR: anchor not unique ({src.count(ANCHOR)} occurrences)")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d5e"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d5e] direct reasoning_effort mapping injected (multi-level thinking)")
