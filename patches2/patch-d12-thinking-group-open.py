#!/usr/bin/env python3
"""Direct2 patch-d12: thinking activityGroup 流式预览文本。

背景（CDP 实测 + 代码调查，2026-08-11）：
  用户期望：thinking 流式中，即使 activityGroup 收起，header 下方也显示几行
  thinking 预览文本（和官方模型 Claude/GPT-5 行为一致）。

  根因分析（双因素）：
    1. evv 函数：对收起的 activityGroup，gHr(e)=true（thinking 非 toolPlaceholder）
       → 进入 filter 分支 → thinking sourceId 不在 staleGroupingBubbleIds 中
       → bubbleIds=[] → 无法从 store 合并 thinking 文本。
    2. ibm 函数：收起时 Rt=null（pbm 不调用）→ See 的 children 为空
       → 即使有数据也不渲染。

  修复：
    F1: evv 增加 hBc(e) 条件 → 纯 thinking 组始终返回完整 sourceIds。
    F2: ibm 收起时，在 header 下方渲染一个 maxHeight=144px 的 thinking 预览区，
        使用 flex column + justify-content:flex-end 实现底部对齐（显示最新内容），
        WebkitMaskImage 渐变遮罩表示上方有更多内容。

注入（幂等）：
  E1 : Te.isOpen thinking 条件（自动展开 + 完成后无条件收起，不管用户手动状态）。
  E2 : CDt workGroup 递归补传 activityGroupControl（[CD2-CTRL-PROPAGATE]）。
  E5 : ibm 内 fe 条件改为 false（[CD2-THINKGROUP-PREVIEW]）。
  F1 : evv 纯 thinking 组返回完整 sourceIds（[CD2-THINKGROUP-BUBBLEIDS]）。
  F2 : ibm 收起时渲染 thinking 预览（[CD2-THINKGROUP-INLINE]）。

幂等: [CD2-THINKGROUP-AUTOOPEN] + [CD2-CTRL-PROPAGATE] + [CD2-THINKGROUP-PREVIEW]
     + [CD2-THINKGROUP-BUBBLEIDS] + [CD2-THINKGROUP-INLINE]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

# ---- E1 ----
MARK = "[CD2-THINKGROUP-AUTOOPEN]"
ANCHOR = "Te={isOpen:Ke=>re(Ke.rowId),isLoading:Ke=>Q().has(Ke.rowId),onOpenChange:"
INJECT = (
    "/*" + MARK + "*/"
    'Te={isOpen:Ke=>(!G().has(Ke.rowId)&&Ke&&'
    'Ke.kind==="activityGroup"&&Array.isArray(Ke.items)&&'
    'Ke.items.some(function(__cdit){return __cdit&&__cdit.kind==="activity"&&'
    '__cdit.step&&__cdit.step.type==="thinking"})&&'
    "(Ke.isStreaming===!0||o())),"
    "isLoading:Ke=>Q().has(Ke.rowId),onOpenChange:"
)
NEW_DISTINCT = '__cdit.step&&__cdit.step.type==="thinking"'

# ---- E2 ----
MARK2 = "[CD2-CTRL-PROPAGATE]"
ANCHOR2 = "h=S=>XE(CDt,{activityStepGap:i,insetRow:!1,row:S,workGroupControl:s,notificationControl:o})"
INJECT2 = (
    "h=S=>XE(CDt,{activityStepGap:i,insetRow:!1,row:S,/*" + MARK2 + "*/"
    "activityGroupControl:r,workGroupControl:s,notificationControl:o})"
)

# ---- E5（已废弃：原 fe=!1 导致流式中显示 "briefly"，现恢复原逻辑）----
MARK5 = "[CD2-THINKGROUP-PREVIEW]"
ANCHOR5 = "fe=ae&&ke.isThinking===!0"
INJECT5 = "fe=!1/*" + MARK5 + "*/"
REVERT5 = "fe=ae&&ke.isThinking===!0"

# ---- F1: evv 含 thinking 的组返回完整 sourceIds ----
MARK6 = "[CD2-THINKGROUP-BUBBLEIDS]"
ANCHOR6 = "return i||!gHr(e)?[...e.sourceIds]"
# 含 thinking 活动的组（不要求纯 thinking，兼容 thinking+tools 混合组）
HAS_THINKING = 'e.items.some(function(__cdt){return __cdt.kind==="activity"&&__cdt.step.type==="thinking"})'
INJECT6 = "return i||!gHr(e)||" + HAS_THINKING + "?[...e.sourceIds]/*" + MARK6 + "*/"

# ---- F2: ibm 收起时渲染 thinking 预览 ----
MARK7 = "[CD2-THINKGROUP-INLINE]"
# 完整匹配 ibm return 语句（memoization + div 结构 + cache update）
ANCHOR7 = (
    't[74]!==Pt||t[75]!==rt?(wt=lde("div",{children:lde("div",{'
    'className:`ui-step-group-header ${st.className}`,style:Pt,children:rt})'
    "}),t[74]=Pt,t[75]=rt,t[76]=wt):wt=t[76],wt"
)
# 含 thinking 活动的行（兼容 thinking+tools 混合组）
HAS_THINKING_F2 = 'n.items.some(function(__cdt){return __cdt.kind==="activity"&&__cdt.step.type==="thinking"})'
FIND_THINKING = 'V.find(function(__cdt){return __cdt.kind==="activity"&&__cdt.step.type==="thinking"})'
INJECT7 = (
    # 扩展 memoization 检查（加入 h/ae/V 三个依赖）
    "t[74]!==Pt||t[75]!==rt||t[77]!==h||t[78]!==ae||t[79]!==V"
    '?(wt=lde("div",{children:['
    # 原 header div
    'lde("div",{className:`ui-step-group-header ${st.className}`,style:Pt,children:rt}),'
    # ---- thinking 预览（仅收起 + 流式中 + 含 thinking 活动 + 有文本）----
    "/*" + MARK7 + "*/"
    "!h&&ae&&" + HAS_THINKING_F2 + "&&" + FIND_THINKING + "?.step?.thinking?.trim()"
    '?lde("div",{style:{maxHeight:144,overflow:"hidden",'
    'display:"flex",flexDirection:"column",justifyContent:"flex-end",'
    'WebkitMaskImage:"linear-gradient(transparent,#000 40%)"},'
    'children:lde(_L,{className:"ui-byyjgo ui-13epnph",'
    "normalized:!0,isStreaming:!0,"
    "children:" + FIND_THINKING + ".step.thinking.trim()})})"
    ":null]}),"
    "t[74]=Pt,t[75]=rt,t[76]=wt,t[77]=h,t[78]=ae,t[79]=V)"
    ":wt=t[76],wt"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

# ---- E1 ----
if MARK in src and NEW_DISTINCT in src:
    print("[patch-d12] E1 already applied, skip")
else:
    if MARK in src:
        # 旧版本迁移（还原锚点再注入）
        for old_try in [
            # v1: entry.step + Q().has 条件
            'Te={isOpen:Ke=>re(Ke.rowId)||(Q().has(Ke.rowId)&&!G().has(Ke.rowId)&&Ke&&Ke.kind==="activityGroup"&&Array.isArray(Ke.items)&&Ke.items.some(function(__cdit){return __cdit&&__cdit.kind==="activity"&&__cdit.entry&&__cdit.entry.step&&__cdit.entry.step.type==="thinking"})),isLoading:Ke=>Q().has(Ke.rowId),onOpenChange:',
            # v2: re(Ke.rowId) 前置（生成结束后不会收起用户手动打开的组）
            '/*[CD2-THINKGROUP-AUTOOPEN]*/Te={isOpen:Ke=>re(Ke.rowId)||(!G().has(Ke.rowId)&&Ke&&Ke.kind==="activityGroup"&&Array.isArray(Ke.items)&&Ke.items.some(function(__cdit){return __cdit&&__cdit.kind==="activity"&&__cdit.step&&__cdit.step.type==="thinking"})&&(Ke.isStreaming===!0||o())),isLoading:Ke=>Q().has(Ke.rowId),onOpenChange:',
        ]:
            if old_try in src:
                src = src.replace(old_try, ANCHOR, 1)
                print("[patch-d12] reverted old E1 injection")
                break
    if src.count(ANCHOR) != 1:
        print(f"[patch-d12] ERROR: Te anchor not found or not unique ({src.count(ANCHOR)})")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d12"))
    src = src.replace(ANCHOR, INJECT, 1)
    print("[patch-d12] E1 thinking condition injected")

# ---- E2 ----
if MARK2 in src:
    print("[patch-d12] E2 already applied, skip")
else:
    n = src.count(ANCHOR2)
    if n == 0:
        print("[patch-d12] ERROR: CDt recursive anchor not found")
        sys.exit(1)
    src = src.replace(ANCHOR2, INJECT2)
    print(f"[patch-d12] E2 CDt activityGroupControl propagation injected x{n}")

# ---- E5（恢复原逻辑：流式中 thinking 组不显示 details，避免 "briefly"）----
if MARK5 in src:
    src = src.replace(INJECT5, REVERT5, 1)
    print("[patch-d12] E5 reverted: fe restored to original logic")
else:
    print("[patch-d12] E5 not applied, skip")

# ---- F1 ----
if MARK6 in src:
    # 检查是否需要更新：最新版用 items.some 而非 hBc
    if "||hBc(e)?[...e.sourceIds]/*" + MARK6 + "*/" in src:
        old_f1 = "||hBc(e)?[...e.sourceIds]/*" + MARK6 + "*/"
        new_f1 = "||" + HAS_THINKING + "?[...e.sourceIds]/*" + MARK6 + "*/"
        src = src.replace(old_f1, new_f1, 1)
        print("[patch-d12] F1 updated: hBc → items.some")
    else:
        print("[patch-d12] F1 already applied (up to date), skip")
else:
    n = src.count(ANCHOR6)
    if n != 1:
        print(f"[patch-d12] ERROR: evv anchor not found or not unique ({n})")
        sys.exit(1)
    src = src.replace(ANCHOR6, INJECT6, 1)
    print("[patch-d12] F1 evv thinking bubbleIds fix injected")

# ---- F2 ----
if MARK7 in src:
    # 检查是否需要更新：最新版用 items.some 而非 hBc
    latest_f2 = HAS_THINKING_F2 in src and FIND_THINKING in src
    if latest_f2:
        print("[patch-d12] F2 already applied (up to date), skip")
    else:
        # 回退旧版 hBc 检查 → 替换为 items.some 检查
        old_hbc = "!h&&ae&&hBc(n)&&"
        if old_hbc in src:
            src = src.replace(old_hbc, "!h&&ae&&" + HAS_THINKING_F2 + "&&", 1)
            # 替换 V[0] 为 V.find(...)
            src = src.replace(
                "V[0]?.step?.thinking?.trim()",
                FIND_THINKING + "?.step?.thinking?.trim()", 1
            )
            src = src.replace(
                "V[0].step.thinking.trim()",
                FIND_THINKING + ".step.thinking.trim()", 1
            )
            print("[patch-d12] F2 updated: hBc → items.some + V.find")
        else:
            # 非常旧的版本，全量替换
            src = src.replace("!h&&hBc(n)&&", "!h&&ae&&" + HAS_THINKING_F2 + "&&", 1)
            src = src.replace("isStreaming:ae,shouldFade:!0,", "isStreaming:!0,", 1)
            src = src.replace(
                'children:lde(_L,{normalized:!0,isStreaming:!0,',
                'children:lde(_L,{className:"ui-byyjgo ui-13epnph",normalized:!0,isStreaming:!0,',
                1
            )
            src = src.replace(
                "V[0]?.step?.thinking?.trim()",
                FIND_THINKING + "?.step?.thinking?.trim()", 1
            )
            src = src.replace(
                "V[0].step.thinking.trim()",
                FIND_THINKING + ".step.thinking.trim()", 1
            )
            print("[patch-d12] F2 fully updated")
else:
    n = src.count(ANCHOR7)
    if n != 1:
        print(f"[patch-d12] ERROR: ibm return anchor not found or not unique ({n})")
        sys.exit(1)
    src = src.replace(ANCHOR7, INJECT7, 1)
    print("[patch-d12] F2 ibm thinking inline preview injected")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
