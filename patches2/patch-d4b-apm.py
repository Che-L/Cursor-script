#!/usr/bin/env python3
"""Direct2 patch-d4b: 修复 direct 模型（variants 为空）在模型选择器里点参数档位抛错。

根因：
  ModelPicker 的 setModelParameter -> APm(e,t,n,i,r)：
    const s = EPm(e,t,{id:n,value:i},{currentMaxMode:r});
    if(!s){
      const o = Phi(e,r) ?? e.variants[0];   // direct 模型 variants=[] -> o=undefined
      return {variant:o, maxMode:r||Rhi(e,o), parameters:o.parameterValues};  // TypeError!
    }
  EPm 开头 `if(e.variants.length===0) return;` -> s=undefined；
  variants 为空时 o=undefined，`o.parameterValues` 抛
  "Cannot read properties of undefined (reading 'parameterValues')"，
  被 React 事件系统吞掉 -> 点击档位毫无反应、参数不写入存储。

修复：o 为空（无 variants 的模型）时**透传**用户刚选的参数：
  保留当前参数列表里除该参数 id 的项 + 追加 {id:n,value:i}。
  后续请求侧 resolveModelParametersForSubmission（patch-13 [CD-PARAMS]）
  直接使用存储参数 -> d5c/d5e 映射成 reasoning_effort。

幂等: [CD2-APM]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-APM]"
ANCHOR = "const o=Phi(e,r)??e.variants[0];return{variant:o,maxMode:r||Rhi(e,o),parameters:o.parameterValues}"
INJECT = (
    "const o=Phi(e,r)??e.variants[0];"
    "/*" + MARK + "*/if(!o)return{variant:{isMaxMode:false},maxMode:r,"
    "parameters:[...(t||[]).filter(function(__q){return __q&&__q.id!==n}),{id:n,value:i}]};"
    "return{variant:o,maxMode:r||Rhi(e,o),parameters:o.parameterValues}"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d4b] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d4b] ERROR: APm anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d4b] ERROR: anchor not unique ({src.count(ANCHOR)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d4b"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d4b] APm variants-empty fallback -> passthrough (picker param click fixed)")
