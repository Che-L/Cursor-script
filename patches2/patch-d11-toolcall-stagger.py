#!/usr/bin/env python3
"""Direct2 patch-d11: 工具卡片错峰出现（并行 tool call 1s 一个，模拟官方节奏）。

背景（bundle 逐层验证）：
  - deepseek-v4-flash 等并行工具模型一次输出 N 个 tool_calls（同一 chunk 或紧邻
    chunk），patch-d8 让卡片在名称到达瞬间全部出现 → 视觉上"一次性全蹦"。
  - 官方模型（Claude 等）串行发射工具调用（想一段出一个 call），事件到达天然隔开，
    卡片一个个出现——与 API 快慢无关，是模型发射节奏。
  - 渲染进程对两条路径完全同一套代码（AgentResponseAdapter 三处 handler 都会建卡：
    handlePartialToolCall / handleToolCallStarted / handleToolCallCompleted，都走
    getOrCreateToolFormerBubbleId + upsertToolFormerBubbleData）。

本补丁在渲染进程建卡入口加 1s 揭示调度器，模拟官方节奏：
  - 新 callId 出场时刻 = max(now, 上次出场时刻 + 1000ms) → 第 1 张立即，后续 1s 一个；
  - reveal 前到达的后续事件（partial/started/completed）只更新缓存，到点以**最新状态**
    建卡——快速完成的工具卡片直接以完成态出场（正好填满"Planning next moves"空窗）；
  - 已出场的 callId 照常即时 upsert（getExistingToolFormerBubbleId 命中）；
  - 串行到达（间隔 >1s）天然不干预，行为与官方一致；仅对"同时刻爆发"错峰。

注入（幂等，各自 MARK）：
  D1 : 模块级 IIFE（锚点 ,Y9s=class FRh{ 前，与适配器同作用域，可引用 yp）定义
       __cdStaggerReveal 并挂到 window
  D2 : handlePartialToolCall 建卡块 → window.__cdStaggerReveal(this,t,g)
  D3 : handleToolCallStarted/Completed 建卡块（x2 同形）→ window.__cdStaggerReveal(this,t,l)

特殊工具（edit/askQuestion/terminal 等）走 specialToolHandlers 提前 return，不经此处，
保持原行为；被覆盖的是 Grep/Glob/Read/ListDir/WebSearch/Task 等并行爆发主力。

幂等: [CD2-STAGGER-DEF] [CD2-STAGGER-S1] [CD2-STAGGER-S2]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

D1_MARK = "[CD2-STAGGER-DEF]"
D1_ANCHOR = ",Y9s=class FRh{"
D1_HELPER = (
    "/*" + D1_MARK + "*/"
    # 前导逗号：锚点 `,Y9s=class FRh{` 前是逗号链（...wGu=class{...},Y9s=class FRh{...}），
    # 若直接 `(function(){...})()` 插入会变成 `wGu=class{...}(function(){...})()`——
    # class 表达式被当函数调用，启动即崩 "Class constructors cannot be invoked without 'new'"。
    # 前导 `,` 把 IIFE 变成逗号链的独立操作数，语义不变。
    ",(function(){"
    "function __cdStaggerReveal(__s,__ctx,__d){"
    "try{"
    "var __q=__s.__cdRevealQ||(__s.__cdRevealQ=new Map),"
    "__id=String((__d&&__d.toolCallId)||''),"
    "__do=function(){yp(function(){"
    "var __u=__s.getOrCreateToolFormerBubbleId(__ctx,__d);"
    "__u!==void 0&&__s.upsertToolFormerBubbleData(__u,__d)"
    "})};"
    "if(!__id){__do();return}"
    "if(__s.getExistingToolFormerBubbleId(__id)!==void 0){__do();return}"
    "if(__q.has(__id)){__q.set(__id,__d);return}"
    "var __now=Date.now(),__last=__s.__cdRevealLast||0,__slot=Math.max(__now,__last+1e3);"
    "__s.__cdRevealLast=__slot;"
    "__q.set(__id,__d);"
    "setTimeout(function(){"
    "try{"
    "var __dd=__q.get(__id);__q.delete(__id);"
    "if(!__s.disposed&&__dd){"
    "var __d2=__dd;"
    "yp(function(){"
    "var __u=__s.getOrCreateToolFormerBubbleId(__ctx,__d2);"
    "__u!==void 0&&__s.upsertToolFormerBubbleData(__u,__d2)"
    "})"
    "}"
    "}catch(__e){}"
    "},Math.max(0,__slot-__now))"
    "}catch(__e2){}"
    "}"
    "window.__cdStaggerReveal=__cdStaggerReveal"
    "})()"
)
D1_INJECT = D1_HELPER + D1_ANCHOR

S1_MARK = "[CD2-STAGGER-S1]"
S1_ANCHOR = (
    "yp(()=>{const f=this.getOrCreateToolFormerBubbleId(t,g);"
    "f!==void 0&&this.upsertToolFormerBubbleData(f,g)})"
)
S1_INJECT = "/*" + S1_MARK + "*/window.__cdStaggerReveal(this,t,g)"

S2_MARK = "[CD2-STAGGER-S2]"
S2_ANCHOR = (
    "yp(()=>{const u=this.getOrCreateToolFormerBubbleId(t,l);"
    "u!==void 0&&this.upsertToolFormerBubbleData(u,l)})"
)
S2_INJECT = "/*" + S2_MARK + "*/window.__cdStaggerReveal(this,t,l)"


def apply_one(src, mark, anchor, inject, expect=1, replace_all=False):
    """通用注入：已打过则 skip；锚点缺失/数量不符则报错返回 None。"""
    if mark in src:
        print(f"    [skip] {mark} already applied")
        return src
    n = src.count(anchor)
    if n == 0:
        print(f"    [error] {mark} anchor not found")
        return None
    if not replace_all and n != expect:
        print(f"    [error] {mark} anchor not unique ({n} != {expect})")
        return None
    return src.replace(anchor, inject) if replace_all else src.replace(anchor, inject, 1)


src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
changed = False

r = apply_one(src, D1_MARK, D1_ANCHOR, D1_INJECT)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {D1_MARK} __cdStaggerReveal helper injected")

r = apply_one(src, S1_MARK, S1_ANCHOR, S1_INJECT)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {S1_MARK} partialToolCall -> stagger")

r = apply_one(src, S2_MARK, S2_ANCHOR, S2_INJECT, expect=2, replace_all=True)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {S2_MARK} started/completed x2 -> stagger")

if changed:
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d11"))
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d11] tool call reveal stagger injected")
else:
    print("[patch-d10] nothing to do")
