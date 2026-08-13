#!/usr/bin/env python3
"""Direct2 patch-d7e (清理版): 移除旧的 [CD2-SUBIMG] 子代理注入。

历史：patch-d7e 曾在子代理 spawn 处（const M=... 之前）注入 __cdsp，把主 Agent
的 <image_files> 路径块拼进任意子代理的 prompt、并覆盖子代理模型。
该方案已被否决（不应拦截/改动别人的子代理）。

现在子代理读图由新方案承担：
  - patch-d7h 注册专属的 vision 子代理类型；
  - patch-d7g 在 i5（client/server 两条 spawn 路径的共同模型解析入口）处，
    仅对 vision 类型做模型覆盖 + 路径块注入（n.prompt 是 rawArgs 同一对象，
    两条路径都消费它，因此本处旧注入完全冗余）。

本清理补丁：
  1. 删除 `/*[CD2-SUBIMG]*/` 到 `const M=function(e,t,n,r,o){const s=e.systemReminder`
     之间的旧 IIFE，恢复原始文本；
  2. 恢复 `(y,__cdsp?r.prompt+__cdsp:r.prompt,...)` → `(y,r.prompt,...)`。
已清理（无标记）→ 直接跳过。幂等: [CD2-SUBIMG]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-SUBIMG]"
START_A = "/*" + MARK + "*/"
ANCHOR_A = "const M=function(e,t,n,r,o){const s=e.systemReminder"
OLD_B = "(y,__cdsp?r.prompt+__cdsp:r.prompt,gF(o.toolCallId),S,P),D=await"
NEW_B = "(y,r.prompt,gF(o.toolCallId),S,P),D=await"

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
changed = False

# 区域 A：删除旧注入 IIFE（标记 → ANCHOR_A 之间）
if START_A in src:
    if src.count(ANCHOR_A) != 1:
        print(f"[patch-d7e] ERROR: anchor A not unique ({src.count(ANCHOR_A)})")
        sys.exit(1)
    ps = src.find(START_A)
    pe = src.find(ANCHOR_A, ps)
    if pe < 0:
        print("[patch-d7e] ERROR: ANCHOR_A not found after marker")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7e"))
    src = src[:ps] + src[pe:]
    changed = True
    print("[patch-d7e] old [CD2-SUBIMG] injection removed")
else:
    print("[patch-d7e] injection A already removed")

# 区域 B：恢复原始 prompt 传参
if NEW_B in src:
    print("[patch-d7e] injection B already removed")
else:
    if src.count(OLD_B) != 1:
        print(f"[patch-d7e] ERROR: anchor B not unique ({src.count(OLD_B)})")
        sys.exit(1)
    if BACKUP and not changed:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7e"))
    src = src.replace(OLD_B, NEW_B, 1)
    changed = True
    print("[patch-d7e] prompt arg restored")

if changed:
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d7e] done")
