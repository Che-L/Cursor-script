#!/usr/bin/env python3
"""Direct2 patch-d5b: cursor-agent-exec 扩展请求体改写器扩展。

在原有 thinking 处理（v1 patch-14）基础上追加：
  1. direct/ 前缀剥离：e.model 去掉 "direct/" 再发上游（上游只认真实模型 id）
  2. thinking 关 -> reasoning_effort:"none"（保留 v1 逻辑）
  3. 打日志 [CD2] 确认实际发出的模型名（替代 relay 日志做验证）

幂等: [CD2-EXT]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-EXT]"
ANCHOR = "}(l,t,n,r,o,null!=s&&s),"
INJECT = (
    "/*" + MARK + "*/(function(){try{"
    "if(e&&typeof e.model===\"string\"&&e.model.indexOf(\"direct/\")===0){e.model=e.model.slice(7)}"
    "var __tp2=(n||[]).find(function(__x){return __x.id===\"thinking\"});"
    "if(__tp2&&String(__tp2.value)===\"false\"){delete e.reasoning;delete e.reasoning_effort;delete e.thinking;e.reasoning_effort=\"none\"}"
    "try{console.log(\"[CD2] upstream model=\"+e.model+(e.reasoning_effort?(\" reasoning_effort=\"+e.reasoning_effort):\"\"))}catch(__e3){}"
    "}catch(__te){}})(),"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d5b] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d5b] ERROR: Rme anchor not found")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d5b"))
src = src.replace(ANCHOR, ANCHOR + INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d5b] extension rewriter: direct/ strip + thinking + log")
