#!/usr/bin/env python3
"""Direct2 patch-d7j: vision 子代理不提供 Task/子代理工具 —— 硬性防环。

背景（vision 子代理无限派生的根因）：
  - Cursor 原生允许子代理嵌套；官方深度限制由 feature flag
    `enableSubagentTaskDepthLimit` 门控，但该 flag 在本 bundle 从未被置位
    （xpe.run→ipe 传给 Vae 的 featureFlags 是硬编码默认集，不含该项）→
    `!e.featureFlags?.enableSubagentTaskDepthLimit` 恒真 → Task 工具在任意
    嵌套深度都发给子代理。
  - vision 子代理 `model: inherit` 继承父（textOnly）模型，看不到图时会
    再次调用 vision 子代理 → 无限循环。

本补丁在 toolset builder（Task 工具入列表处）对"当前 agent 是 vision
子代理"的会话跳过 Task 工具：
  - vision 子代理无法派生任何子代理 → 死循环不可能发生；
  - 主 Agent 调用 vision 子代理不受影响（判定只看当前运行会话的
    subagentConfig，与同函数内 ci-investigator 判定同一模式）。

判定复用同函数内已有模式：
  void 0!==e.subagentConfig&&Yj(e.subagentConfig.subagent_type)==="ci-investigator"
（Yj 为模块级函数，同作用域可用；custom 子代理的
subagent_type.type.case==="custom"，Yj 返回其 name，如 "vision"）。

幂等: [CD2-NOVISIONTASK]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-NOVISIONTASK]"
ANCHOR = 'const B=e.taskToolProps;if(B&&!y){'
INJECT = (
    'const B=e.taskToolProps;if(B&&!y&&!('
    'void 0!==e.subagentConfig&&Yj(e.subagentConfig.subagent_type)==="vision"'
    ')){'
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d7j] already applied, skip")
    sys.exit(0)
if src.count(ANCHOR) != 1:
    print(f"[patch-d7j] ERROR: anchor not unique ({src.count(ANCHOR)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7j"))
src = src.replace(ANCHOR, '/*' + MARK + '*/' + INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d7j] vision subagent Task tool omitted (loop breaker)")
