#!/usr/bin/env python3
"""Direct2 patch-d11b: BYOK thinking 标题走 markdown 解析（thinkingStyle 无条件 → CODEX）。

背景（bundle 逐层验证）：
  - thinkingDelta 消息带 thinkingStyle 字段（枚举 UNSPECIFIED=0/DEFAULT=1/CODEX=2/GPT5=3）。
    本地 agent（BYOK）的 config.thinkingStyle 整包 zero 处赋值 → 恒为 undefined →
    渲染进程 convertAgentThinkingStyleToConversationThinkingStyle 落到 DEFAULT →
    ThinkingLine parseHeaders=false → 标题固定 "Thought"。
  - 官方 Codex 模型带 CODEX → parseHeaders=true → 标题取 thinking 文本的 markdown 头
    （**加粗** 或 # 标题），正文剥掉标题行，时长显示 "X.Xs"。这是官方 thinking 观感之一。
  - 渲染端 parseHeaders 有内容驱动的自动回退：thinking 文本无 markdown 头时
    （U7r 扫不出 title）标题仍回退 "Thought"，正文原样——所以无条件开 CODEX
    对不带 header 的模型零影响，无需额外兜底代码。
  - 扩展 consumeStream 是本地 agent thinking 的唯一发射点（Q.thinkingDelta(t,
    this.thinkingStyle)），子代理共用同一路径，一处改动全覆盖。

本补丁：thinkingDelta 的 thinkingStyle **无条件改传 CODEX=2**（所有模型、所有渠道
的本地链路统一走 Codex 观感）；不再保留 config 显式风格（如 GPT5=3 会被覆盖，
渲染端对 GPT5 无专属分支，当前表现与 DEFAULT 相同）。

注入（幂等 + 升级）：
  E1 : Q.thinkingDelta(t,this.thinkingStyle) → /*[CD2-THINKSTYLE-CODEX-ALL]*/Q.thinkingDelta(t,2)
  升级 : 旧注入 /*[CD2-THINKSTYLE-CODEX]*/Q.thinkingDelta(t,void 0===this.thinkingStyle?2:this.thinkingStyle)
         → 新注入（幂等标记切换，避免 patch-direct2.sh 重跑报锚点找不到）

注意：parseHeaders 只影响标题与正文剥头，展开/收起逻辑（ThinkingLine 的 loading 分支）
不受影响——thinking 结束后仍默认收起（那是 patch-d10 同族里另一个议题，未包含）。

幂等: [CD2-THINKSTYLE-CODEX-ALL]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-THINKSTYLE-CODEX-ALL]"
OLD_MARK = "[CD2-THINKSTYLE-CODEX]"
ANCHOR = "Q.thinkingDelta(t,this.thinkingStyle)"
INJECT = "/*" + MARK + "*/Q.thinkingDelta(t,2)"
OLD_INJECT = "/*" + OLD_MARK + "*/Q.thinkingDelta(t,void 0===this.thinkingStyle?2:this.thinkingStyle)"

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d11b] already applied (all-CODEX), skip")
    sys.exit(0)

if OLD_MARK in src:
    # 升级路径：旧注入（undefined 才兜底）→ 新注入（无条件）
    if OLD_INJECT not in src:
        print("[patch-d11b] ERROR: old CD2-THINKSTYLE-CODEX inject not found")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d11b-all"))
    src = src.replace(OLD_INJECT, INJECT, 1)
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d11b] thinkingDelta thinkingStyle upgraded -> unconditional CODEX (2)")
    sys.exit(0)

if ANCHOR not in src:
    print("[patch-d11b] ERROR: thinkingDelta anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d11b] ERROR: anchor not unique ({src.count(ANCHOR)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d11b"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d11b] thinkingDelta thinkingStyle -> unconditional CODEX (2) injected")
