#!/usr/bin/env python3
"""Direct2 patch-d8: tool call 全链路流式（官方同款观感，无静默间隙）。

背景（bundle 逐层验证）：
  - wire 层：SSE 分片返回 tool_calls，OpenAI chat provider 的 doStream 已把每个分片
    转成 `tool-call-delta`，参数完整且可解析时再发 `tool-call`。
  - AI SDK `L` 层：`tool-call-delta` 被 `toolCallStreaming` 门控（默认 !1）；executor
    两处 `fo({model:this.model,...})` 都没传 `experimental_toolCallStreaming` → delta 全丢。
  - agent consumeStream：`tool-call-delta` 分支只用于 token 计数，不发任何 UI 事件。
  - 上游 deepseek：先发 `id+name`（arguments 为空）再整坨发参数；doStream 在参数为空时
    不发任何事件 → L 层收不到 streaming-start → 卡片只能等参数到齐才出现 →
    "thinking 完了突然冒出完整卡片"。

本补丁让工具卡片在模型开始输出工具调用（名称到达）的那一刻立即出现（loading 态，
含工具名），随后参数到齐、执行、输出流式 —— 全程无空窗，与官方观感一致。

注入（幂等，各自 MARK；对官方模型路径同为无害增强）：
  E1 : executor 两处 `fo({model:this.model,` → `experimental_toolCallStreaming:!0,`
  E3 : doStream 首个 tool-call chunk 创建处，arguments 为空时补发空 `tool-call-delta`，
       保证名称到达即触发 L 层的 `tool-call-streaming-start`
  E2A: module 级注入 `__cdStreamToolCall`（工具名 → 最小 protobuf toolCall 映射，未映射
       返回 null = 回退现状）
  E2B: consumeStream 分支处理 streaming-start/delta/tool-call → 发 `Q.partialToolCall`
       让 UI 立即出卡片；tool-call-delta 保留原 token 计数

幂等: [CD2-TOOLSTREAM-E1] [CD2-TOOLSTREAM-E3] [CD2-TOOLSTREAM-E2A] [CD2-TOOLSTREAM-E2B]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

# ---------------------------------------------------------------------------
# E1: 开启 AI SDK 工具调用流式（两处 executor 调用点）
# ---------------------------------------------------------------------------
E1_MARK = "[CD2-TOOLSTREAM-E1]"
E1_ANCHOR = "fo({model:this.model,"
E1_INJECT = 'fo({model:this.model,/*' + E1_MARK + '*/experimental_toolCallStreaming:!0,'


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

# --- E1 ---
r = apply_one(src, E1_MARK, E1_ANCHOR, E1_INJECT, expect=2, replace_all=True)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {E1_MARK} x2 executor fo() calls")

# --- E3 ---
E3_MARK = "[CD2-TOOLSTREAM-E3]"
E3_ANCHOR = (
    'l[c]={id:e.id,type:"function",function:{name:e.function.name,'
    'arguments:null!=(r=e.function.arguments)?r:""},hasFinished:!1};const a=l[c];'
)
E3_INJECT = E3_ANCHOR + (
    "/*" + E3_MARK + "*/"
    "if(a.function&&a.function.name&&(!a.function.arguments||0===a.function.arguments.length))"
    't.enqueue({type:"tool-call-delta",toolCallType:"function",toolCallId:a.id,'
    'toolName:a.function.name,argsTextDelta:""});'
)
r = apply_one(src, E3_MARK, E3_ANCHOR, E3_INJECT)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {E3_MARK} doStream name-arrival empty delta")

# --- E2A: module 级工具名→最小 toolCall 映射 ---
E2A_MARK = "[CD2-TOOLSTREAM-E2A]"
E2A_ANCHOR = 'const qF=(0,as.h)("interaction-handler"),'
E2A_HELPER = (
    "/*" + E2A_MARK + "*/"
    "var __cdStreamToolCall=function(__n){try{switch(String(__n)){"
    'case"Grep":return new U.Dm_({tool:{case:"grepToolCall",value:new Rf.j({})}});'
    'case"Glob":return new U.Dm_({tool:{case:"globToolCall",value:new _h.FM({})}});'
    'case"ListDir":return new U.Dm_({tool:{case:"lsToolCall",value:new og.q({})}});'
    'case"ReadFile":case"Read":return new U.Dm_({tool:{case:"readToolCall",value:new Uv.D8({})}});'
    'case"ApplyPatch":case"Edit":case"Write":return new U.Dm_({tool:{case:"editToolCall",value:new jm.T6({})}});'
    'case"RunTerminalCommand":case"RunCommand":case"bash":case"pi_bash":return new U.Dm_({tool:{case:"shellToolCall",value:new dC.$M({})}});'
    'case"Task":case"Subagent":case"subagent":return new U.Dm_({tool:{case:"taskToolCall",value:new U.U4S({})}});'
    'case"Plan":return new U.Dm_({tool:{case:"createPlanToolCall",value:new Hd.Ih({})}});'
    'case"WebSearch":return new U.Dm_({tool:{case:"webSearchToolCall",value:new Zb.pn({})}});'
    'case"WebFetch":return new U.Dm_({tool:{case:"webFetchToolCall",value:new bb.fd({})}});'
    'case"Delete":return new U.Dm_({tool:{case:"deleteToolCall",value:new bm.Y({})}});'
    'case"AskQuestion":return new U.Dm_({tool:{case:"askQuestionToolCall",value:new zl.OU({})}});'
    'case"UpdateTodos":return new U.Dm_({tool:{case:"updateTodosToolCall",value:new yd.bk({})}});'
    'case"SendMessage":return new U.Dm_({tool:{case:"sendMessageToolCall",value:new DS.wl({})}});'
    'case"SemSearch":return new U.Dm_({tool:{case:"semSearchToolCall",value:new Zk.ks({})}})}'
    "return null}catch(__e){return null}};"
)
r = apply_one(src, E2A_MARK, E2A_ANCHOR, E2A_HELPER + E2A_ANCHOR)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {E2A_MARK} __cdStreamToolCall helper injected")

# --- E2B: consumeStream 三态事件 → Q.partialToolCall ---
E2B_MARK = "[CD2-TOOLSTREAM-E2B]"
E2B_ANCHOR = (
    'else"tool-call-delta"===c.type&&await this.emitTokenDeltaFromChars(e,c.argsTextDelta);'
)
E2B_INJECT = (
    'else"tool-call"===c.type||"tool-call-delta"===c.type||"tool-call-streaming-start"===c.type?'
    "await /*" + E2B_MARK + "*/"
    "(async function(__t,__e,__c){try{"
    'if("tool-call-delta"===__c.type)await __t.emitTokenDeltaFromChars(__e,__c.argsTextDelta);'
    "var __g=globalThis.__cdToolStreamS||(globalThis.__cdToolStreamS={n:{},a:{}}),"
    "__id=String(__c.toolCallId),__nm=String(__c.toolName||\"\");"
    'if("tool-call-streaming-start"===__c.type){'
    "__g.n[__id]=__nm;__g.a[__id]=\"\";"
    "var __tc=__cdStreamToolCall(__nm);"
    "try{console.log(\"[CD2-TOOLSTREAM] toolCallStart id=\"+__id+\" name=\"+__nm)}catch(__q){}"
    "if(__tc)await __t.interactionProvider.sendUpdate(__e,Q.partialToolCall(__id,__tc,__t.invocationId))"
    '}else if("tool-call-delta"===__c.type){'
    'if(__g.n[__id])__g.a[__id]=(__g.a[__id]||"")+String(__c.argsTextDelta||"")'
    "}else{delete __g.n[__id];delete __g.a[__id]}"
    "}catch(__x){}})(this,e,c):"
    '"tool-call-delta"===c.type&&await this.emitTokenDeltaFromChars(e,c.argsTextDelta);'
)
r = apply_one(src, E2B_MARK, E2B_ANCHOR, E2B_INJECT)
if r is None:
    sys.exit(1)
if r is not src:
    src = r
    changed = True
    print(f"    [ok] {E2B_MARK} consumeStream streaming events -> partialToolCall")

if changed:
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d8"))
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d8] tool-call streaming injected")
else:
    print("[patch-d8] nothing to do")
