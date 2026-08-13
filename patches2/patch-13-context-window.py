#!/usr/bin/env python3
# patch-13: 上下文长度显示 + 模型参数下发。
#
# 1. [CD-CTX]    ComposerDataService.getContextWindowStatus():
#    tokenLimit 原本只能来自服务端 prompt breakdown（本地直连路径永远没有），
#    导致 composer 输入区的上下文指示器空白。兜底：从 window.__cdContextWindows
#    （patch-11/12 按 cd-direct-config 注册的 模型名 -> contextWindow 映射）取值。
# 2. [CD-CTX-FACTORY] composer 数据工厂：新对话创建时直接预置
#    contextUsagePercent/contextTokensUsed/contextTokenLimit（来自模型 contextWindow），
#    未发第一条消息前指示器就能显示 "0/上下文"。
# 3. [CD-PARAMS]  ModelConfigService.resolveModelParametersForSubmission():
#    模型无 variants 时 jln 返回 undefined，选择器里改的参数（thinking 开关）不会下发。
#    补丁：有偏好参数时直接返回 [{id,value}]，走扩展 -> relay -> 上游。
# 4. [CD-CTRAY]   上下文托盘按钮可用性：原逻辑要求 promptTokenBreakdown（服务端
#    breakdown）非空才显示；直连路径永远没有 -> 按钮整个不渲染。
#    补丁：__cdContextWindows 里有该模型时也显示（0 / contextWindow）。
# 5. [CD-CTRAY2/3/4/5] 上下文环显示层兜底：恢复的会话 composerData
#    contextTokenLimit 是 undefined；用 __cdContextWindows 做百分比/tokens/limit 兜底，
#    并放宽渲染门槛。
# 6. [CD-TRAY-BD] 上下文托盘数据 (V())：扩展本地估算的 promptTokenBreakdown 里
#    maxTokens=0（扩展硬编码），导致托盘显示 "0% Full / 0 Tokens"。
#    补丁：maxTokens<=0 时从 __cdContextWindows[modelName] 补到 breakdown，让托盘
#    显示真实的 "~xx% Full / used / limit"。
# 7. [CD-CHKPT]  handleConversationCheckpoint tokenDetails.maxTokens 兜底：
#    扩展 checkpoint 的 tokenDetails.maxTokens 硬编码 0 → D6u() 早期 return →
#    contextTokensUsed / contextTokenLimit / contextUsagePercent 全 undefined →
#    上下文环永远 0%。补丁：在 D6u/I6u 调用前，maxTokens<=0 时从
#    __cdContextWindows[modelName] 补上真实上下文窗口大小，一举修复环百分比、
#    tokens 显示和托盘数据（因为 I6u 的 breakdown.maxTokens 也被修正）。
#
# 兼容 terser 美化后的 bundle：anchor 匹配先去空白后匹配，只用 isspace 去空白，
# 不触碰任何 token 内容。
import sys, os


def norm(s):
    return "".join(c for c in s if not c.isspace())


def replace_norm(src, old, new):
    """在 src 中找到与 old 去空白等价的一段，用 new 替换（new 通常是在 old 基础上注入）。
    返回 (替换后的源, 是否成功)。"""
    n_old = norm(old)
    n_src = norm(src)
    i = n_src.find(n_old)
    if i == -1:
        return src, False
    # 把归一化位置映射回原 src 的绝对区间 [start, end)
    idx = 0
    matches = []
    for s_ch in src:
        if not s_ch.isspace():
            matches.append(idx)
        idx += 1
    # matches[k] = 归一化第 k 个非空白字符在 src 的绝对下标
    start = matches[i]
    end = matches[i + len(n_old) - 1] + 1
    return src[:start] + new + src[end:], True


WORKBENCH = sys.argv[1]
BACKUP_DIR = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD-CTX]"

# ---- 1) getContextWindowStatus 兜底 ----
OLD_CTX = ("getContextWindowStatus(e){try{const t=this.getComposerDataIfLoaded(e),"
           "n=t?.contextUsagePercent,i=t?.contextTokensUsed,r=t?.contextTokenLimit;"
           "return n!==void 0?{percentageRemaining:100-n,tokensUsed:i,tokenLimit:r}:void 0}catch{return}}")
NEW_CTX = ("getContextWindowStatus(e){try{const t=this.getComposerDataIfLoaded(e),"
           "n=t?.contextUsagePercent,i=t?.contextTokensUsed,r=t?.contextTokenLimit;"
           "if(n!==void 0)return{percentageRemaining:100-n,tokensUsed:i,tokenLimit:r};"
           "/*[CD-CTX]*/try{const __mn=t?.modelConfig?.modelName;"
           "const __cw=window.__cdContextWindows&&__mn?window.__cdContextWindows[__mn]:void 0;"
           "if(__cw&&__cw>0)return{percentageRemaining:100,tokensUsed:0,tokenLimit:__cw}}catch(__e3){}"
           "return void 0}catch{return}}")

# ---- 2) composer 工厂预置 ----
OLD_FACT = ("contextUsagePercent:void 0,contextTokensUsed:void 0,contextTokenLimit:void 0,"
            "promptTokenBreakdown:void 0")
UNMARKED_FACT = ("contextUsagePercent:(window.__cdContextWindows&&e&&e.modelName&&window.__cdContextWindows[e.modelName]>0?0:void 0),"
                 "contextTokensUsed:(window.__cdContextWindows&&e&&e.modelName&&window.__cdContextWindows[e.modelName]>0?0:void 0),"
                 "contextTokenLimit:(window.__cdContextWindows&&e&&e.modelName?window.__cdContextWindows[e.modelName]:void 0),"
                 "promptTokenBreakdown:void 0")
NEW_FACT = "/*[CD-CTX-FACTORY]*/" + UNMARKED_FACT

# ---- 3) 参数直接下发 ----
OLD_PARAMS = ("resolveModelParametersForSubmission(e,t,n){const i=this.getAvailableDefaultModels().find(o=>o.name===e);"
              "if(!i||!i.parameterDefinitions||i.parameterDefinitions.length===0)return[];"
              "const r=t&&t.length>0?t:this.getModelParameterPreferences(e)?.parameters??[];"
              "return jln(i,r,n)?.parameterValues??[]}")
NEW_PARAMS = ("resolveModelParametersForSubmission(e,t,n){const i=this.getAvailableDefaultModels().find(o=>o.name===e);"
              "if(!i||!i.parameterDefinitions||i.parameterDefinitions.length===0)return[];"
              "const r=t&&t.length>0?t:this.getModelParameterPreferences(e)?.parameters??[];"
              "/*[CD-PARAMS]*/try{if(r&&r.length>0)return r.map(function(__p2){return{id:__p2.id,value:__p2.value}})}catch(__e4){}"
              "return jln(i,r,n)?.parameterValues??[]}")


# ---- 4) 上下文托盘可用性 ----
OLD_TRAY = "Y=pe(()=>V()!==void 0),[G,K]=Ge(!1);"
NEW_TRAY = ("/*[CD-CTRAY]*/Y=pe(()=>V()!==void 0||"
            "(!e.bubbleId&&!!window.__cdContextWindows&&!!(S()?.modelConfig?.modelName)&&"
            "window.__cdContextWindows[S().modelConfig.modelName]>0)),[G,K]=Ge(!1);")

# ---- 5) 上下文环显示层兜底 ----
CD_CTX_HELPER = ("function(){try{const __p9=t.composerDataService.getComposerData(e.composerDataHandle);"
                 "const __mn9=__p9?.modelConfig?.modelName;"
                 "const __cw9=window.__cdContextWindows&&__mn9?window.__cdContextWindows[__mn9]:void 0;"
                 "return __cw9>0?__cw9:void 0}catch(__e9){return void 0}}")
# Ue: 百分比
OLD_U = "return bt!==void 0&&mt!==void 0&&mt>0?bt/mt*100:pt?.contextUsagePercent})"
NEW_U = ("if(bt!==void 0&&mt!==void 0&&mt>0)return bt/mt*100;"
         "/*[CD-CTRAY2]*/try{const __mn=pt?.modelConfig?.modelName;"
         "const __cw=window.__cdContextWindows&&__mn?window.__cdContextWindows[__mn]:void 0;"
         "if(__cw&&__cw>0){const __tu=pt?.promptTokenBreakdown?.totalUsedTokens;"
         "if(typeof __tu===\"number\"&&__tu>0)return Math.min(100,__tu/__cw*100);return 0}"
         "}catch(__e){}return pt?.contextUsagePercent})")
# Re: tokensUsed
OLD_RE = "getComposerData(e.composerDataHandle)?.contextTokensUsed})"
NEW_RE = "getComposerData(e.composerDataHandle)?.contextTokensUsed??(/*[CD-CTRAY3]*/" + CD_CTX_HELPER + "===void 0?void 0:0)})"
# Le: tokenLimit
OLD_LE = "getComposerData(e.composerDataHandle)?.contextTokenLimit})"
NEW_LE = "getComposerData(e.composerDataHandle)?.contextTokenLimit??(/*[CD-CTRAY4]*/" + CD_CTX_HELPER + ")})"
# 环的渲染门槛
OLD_GATE = "(Ue()!==void 0||nt().fileSpecific.length>0)}"
NEW_GATE = ("(Ue()!==void 0||nt().fileSpecific.length>0||(function(){try{"
            "const __p8=t.composerDataService.getComposerData(e.composerDataHandle);"
            "const __mn8=__p8?.modelConfig?.modelName;"
            "return !!(window.__cdContextWindows&&__mn8&&window.__cdContextWindows[__mn8]>0)}catch(__e8){return false}})())}")

# ---- 6) 托盘 maxTokens 兜底 ----
# 压缩原版（pristine minified）形态（无分号、箭头函数）：
#   V=pe(()=>{if(!e.bubbleId)return QJf(S().promptTokenBreakdown)})
# 扩展本地估算的 breakdown 里 maxTokens=0 -> 托盘显示 "0% Full / 0 Tokens"。
# 补丁：maxTokens<=0 时从 __cdContextWindows[modelName] 补进去再 QJf。
OLD_V = "V=pe(()=>{if(!e.bubbleId)return QJf(S().promptTokenBreakdown)})"
NEW_V = ("V=pe(()=>{if(!e.bubbleId){/*[CD-TRAY-BD]*/try{"
         "const __bd=S().promptTokenBreakdown;"
         "if(__bd&&(__bd.maxTokens===void 0||__bd.maxTokens<=0)){"
         "const __mnb=S()?.modelConfig?.modelName;"
         "const __cwb=window.__cdContextWindows&&__mnb?window.__cdContextWindows[__mnb]:void 0;"
         "if(__cwb&&__cwb>0){const __nb=Object.assign({},__bd,{maxTokens:__cwb});return QJf(__nb)}}}"
         "catch(__eb){}return QJf(S().promptTokenBreakdown)}})")

# CTRAY2 升级：原美化注入为 `if (__cw && __cw > 0) return 0;`，
# 改为用 promptTokenBreakdown.totalUsedTokens 算真实百分比。
OLD_U2 = "      if (__cw && __cw > 0) return 0;\n"
NEW_U2 = ("      if (__cw && __cw > 0) {\n"
          "        const __tu = pt?.promptTokenBreakdown?.totalUsedTokens;\n"
          "        if (typeof __tu === \"number\" && __tu > 0) return Math.min(100, __tu / __cw * 100);\n"
          "        return 0;\n"
          "      }\n")

# ---- 7) handleConversationCheckpoint: tokenDetails.maxTokens 兜底 ----
# 扩展的 tokenDetails.maxTokens 硬编码 0 → D6u() 直接 return undefined →
# contextTokensUsed/contextTokenLimit/contextUsagePercent 全 undefined → 圈永远 0%。
# 补丁：D6u/I6u 之前用 __cdContextWindows[modelName] 补上 maxTokens，
# 一举修复圈百分比、tokens 显示和托盘数据。
OLD_CHECKPOINT = ("a=o.tokenDetails,c=I6u(a),l=R6u(a),u=Date.now(),"
                  "h=D6u(a,n?.modelName!==\"default\")")
NEW_CHECKPOINT = ("a=o.tokenDetails,"
                  "/*[CD-CHKPT]*/__cdCkpt=(function(){try{if(a&&(a.maxTokens===void 0||a.maxTokens<=0)){"
                  "var __mnC=n?.modelName;"
                  "var __cwC=window.__cdContextWindows&&__mnC?"
                  "window.__cdContextWindows[__mnC]:void 0;"
                  "if(__cwC&&__cwC>0){a.maxTokens=__cwC;"
                  "if(a.breakdown&&(a.breakdown.maxTokens===void 0||a.breakdown.maxTokens<=0))"
                  "a.breakdown.maxTokens=__cwC}}}catch(__eC){}})(),"
                  "c=I6u(a),l=R6u(a),u=Date.now(),"
                  "h=D6u(a,n?.modelName!==\"default\")")


def main():
    src = open(WORKBENCH, encoding="utf-8").read()

    changed = 0
    for name, old, new, mark in (
        ("getContextWindowStatus", OLD_CTX, NEW_CTX, MARK),
        ("composer 工厂", OLD_FACT, NEW_FACT, "[CD-CTX-FACTORY]"),
        ("resolveModelParametersForSubmission", OLD_PARAMS, NEW_PARAMS, "[CD-PARAMS]"),
        ("上下文托盘可用性", OLD_TRAY, NEW_TRAY, "[CD-CTRAY]"),
        ("上下文环百分比", OLD_U, NEW_U, "[CD-CTRAY2]"),
        ("上下文环 tokensUsed", OLD_RE, NEW_RE, "[CD-CTRAY3]"),
        ("上下文环 tokenLimit", OLD_LE, NEW_LE, "[CD-CTRAY4]"),
        ("上下文环门槛", OLD_GATE, NEW_GATE, "__p8"),
        ("托盘 maxTokens 兜底", OLD_V, NEW_V, "__nb"),
        ("CTRAY2 真实百分比升级", OLD_U2, NEW_U2, "Math.min(100, __tu"),
        ("checkpoint maxTokens 兜底", OLD_CHECKPOINT, NEW_CHECKPOINT, "__cwC"),
    ):
        if mark in src:
            print(f"    [skip] {name} 已有 {mark}")
            continue
        # 1) 精确匹配（美化后可直接匹配）；2) 去空白匹配
        if old in src:
            src = src.replace(old, new, 1)
            changed += 1
            print(f"    [ok] {name} 已注入")
        else:
            replaced, ok = replace_norm(src, old, new)
            if ok:
                src = replaced
                changed += 1
                print(f"    [ok] {name} 已注入（去空白匹配）")
            elif name == "composer 工厂" and (UNMARKED_FACT in src):
                src = src.replace(UNMARKED_FACT, NEW_FACT, 1)
                changed += 1
                print(f"    [ok] {name} 补 marker")
            elif name == "composer 工厂":
                replaced2, ok2 = replace_norm(src, UNMARKED_FACT, NEW_FACT)
                if ok2:
                    src = replaced2
                    changed += 1
                    print(f"    [ok] {name} 补 marker（去空白匹配）")
                else:
                    print(f"    [warn] {name} 锚点未找到")
            else:
                print(f"    [warn] {name} 锚点未找到")

    if changed == 0:
        print("    [warn] patch-13 无变更")
        sys.exit(1)

    if BACKUP_DIR:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        with open(os.path.join(BACKUP_DIR, "workbench.desktop.main.js"), "wb") as f:
            f.write(open(WORKBENCH, "rb").read())
    with open(WORKBENCH, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"    [ok] patch-13: 上下文显示兜底 + 参数下发 (变更 {changed} 处)")


if __name__ == "__main__":
    main()
