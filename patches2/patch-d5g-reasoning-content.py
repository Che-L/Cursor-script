#!/usr/bin/env python3
"""Direct2 patch-d5g: chat doStream 识别 DeepSeek `delta.reasoning_content` → reasoning chunk。

背景（debug-mode 验证）：
  direct 请求走扩展 AI SDK 的 OpenAI chat provider（`Jde.doStream`, /chat/completions）。
  上游（opencode.ai/zen/go/v1，deepseek-v4-flash + reasoning_effort=high）流式返回
  `delta.reasoning_content`（thinking 文本），但该解析器只处理 `delta.content` /
  `delta.tool_calls`，`reasoning_content` 被整体丢弃 → UI 看不到 thinking，用户只能干等。
  （H1 已排除：curl 验证上游确实返回 reasoning_content + reasoning_tokens。）

  注：fullStream 规范化层与 agent 层原生支持 `{type:"reasoning", textDelta}` chunk
  （`"reasoning"===n.type&&(null==b?(b={type:"text",text:n.textDelta},N.push(b)):b.text+=n.textDelta)`），
  所以只需在 delta 处理处把 reasoning_content 转成 reasoning chunk，后续链路全通。

注入：
  在 `null!=T.content&&t.enqueue({type:"text-delta",textDelta:T.content})` 前插入：
    reasoning_content 非空 → enqueue {type:"reasoning", textDelta: 该值}
  对没有 reasoning_content 的官方模型响应无副作用（null 检查跳过）。

幂等: [CD2-REASONING-CONTENT]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-REASONING-CONTENT]"
ANCHOR = 'null!=T.content&&t.enqueue({type:"text-delta",textDelta:T.content})'
INJECT = (
    "/*" + MARK + "*/"
    'if(null!=T.reasoning_content&&""!==T.reasoning_content)'
    't.enqueue({type:"reasoning",textDelta:T.reasoning_content});'
    + ANCHOR
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d5g] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d5g] ERROR: chat doStream delta anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d5g] ERROR: anchor not unique ({src.count(ANCHOR)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d5g"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d5g] reasoning_content -> reasoning chunk injected")
