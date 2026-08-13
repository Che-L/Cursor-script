#!/usr/bin/env python3
"""Direct2 patch-d5h: 扩展 AI SDK 的 chat completion chunk schema 加 reasoning_content。

背景（debug-mode 定位）：
  patch-d5g 在 doStream 里注入 `T.reasoning_content` 判断，但实测 A 探针 1003 次全部
  `undefined`。根因：AI SDK 用 zod schema（`Ude`）解析流式 SSE chunk，delta 只定义
  `role/content/function_call/tool_calls`，zod 默认 strip 未知字段 → 上游返回的
  `reasoning_content` 在 schema 解析时就丢了，doStream 永远拿不到。

修复：
  在 Ude schema 的 delta 定义里加 `reasoning_content:Yt.Yj().nullish()`，
  让 schema 保留该字段 → doStream 的 patch-d5g 才能看到并转成 reasoning chunk。

幂等: [CD2-REASONING-CONTENT-SCHEMA]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-REASONING-CONTENT-SCHEMA]"
ANCHOR = 'delta:Yt.Ik({role:Yt.k5(["assistant"]).nullish(),content:Yt.Yj().nullish()'
INJECT = (
    '/*' + MARK + '*/delta:Yt.Ik({role:Yt.k5(["assistant"]).nullish(),'
    'content:Yt.Yj().nullish(),reasoning_content:Yt.Yj().nullish()'
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d5h] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d5h] ERROR: Ude delta schema anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d5h] ERROR: anchor not unique ({src.count(ANCHOR)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d5h"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d5h] Ude delta schema + reasoning_content injected")
