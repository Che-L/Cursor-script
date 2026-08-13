#!/usr/bin/env python3
"""Direct2 patch-d7k: 非 textOnly（视觉）模型下隐藏 vision 子代理。

需求：当父模型 NOT textOnly（即模型本身支持看图，如 mimo-v2.5）时，
vision 子代理应自动"隐藏"——具体指模型在 Task 工具的可用子代理类型目录
（availableSubagentTypesDescription / subagentConfigs）里看不到 vision 类型，
从而不会主动调用它（视觉模型自己就能看图，无需 vision 子代理）。

根因（用户记忆中的"前几版本功能"核实）：此前从未实现过显隐逻辑。
现有 d7i/d7g 只做"内置分发 + textOnly 父模型时模型覆盖"，不控制可见性。

实现（两层注入，都在扩展 bundle）：
  1) [CD2-VISIONHIDE] xpe.run 的 ipe 构造处（d7c 同锚点）：把当前请求父模型的
     textOnly 状态记录到 globalThis：
       __cdCurTextOnly = true/false（当前请求父模型是否 textOnly —— 主判定）
       __cdTextOnlyByModel[modelName] = true/false（按模型记录，兜底/并发隔离）
     在 ipe 的 config 对象里塞一个副作用属性 __cdvh（IIFE，返回 undefined），
     利用对象求值时执行。
  2) [CD2-VISIONHIDE-VJ] Vj 的三处调用点（u=/E=/f=），把 customSubagents 参数
     包一层 IIFE 过滤 name==="vision"：当 `!__cdCurTextOnly` 时过滤。
     toolset builder 同步构建、Vj 同步调用，读到的 __cdCurTextOnly 即当前
     请求父模型的 textOnly 状态（xpe.run 先于 agent 循环执行，时序正确）。

注意：toolset builder 的入参 e.modelInfo 可能为 undefined（代码里显式处理过
`void 0 === e.modelInfo`），因此**不依赖** e.modelInfo.modelName 作为 key，
而是直接读全局布尔 __cdCurTextOnly（同一请求内由注入 1 先行写入）。

边界：
  - 仅按 name==="vision" 精确匹配（我们内置 vision.md 的 frontmatter name）。
  - textOnly 父模型（deepseek-v4-flash，请求带 __cd_text_only 标记）→
    __cdCurTextOnly=true → 保留 vision（textOnly 模型需要 vision 子代理读图）。
  - 视觉父模型（mimo-v2.5，无标记）→ false → vision 被过滤。
  - 子代理自身的 toolset 同样走这些调用点：vision 子代理跑在视觉模型上
    （无标记）→ 自己也不暴露 vision 类型（无影响，d7j 已去掉其 Task 工具）。

幂等: [CD2-VISIONHIDE]（区域自替换）+ [CD2-VISIONHIDE-VJ]（区域自替换，3 处）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

# ---------------------------------------------------------------
# 注入 1：xpe.run ipe 处记录 textOnly 状态（d7c 锚点内）
# ---------------------------------------------------------------
A_START = "/*[CD2-VISIONHIDE]*/"
A_ANCHOR = "ipe({/*[CD2-ENABLEIMAGES]*/enableImageFiles:"
A_TAIL = (
    "/*[CD2-VISIONHIDE]*/__cdvh:(function(){try{"
    'if(typeof globalThis!=="undefined"){'
    'var __dbv=(globalThis.__cdTextOnlyByModel=globalThis.__cdTextOnlyByModel||{});'
    'var __mk=String((h&&h.modelDetails&&h.modelDetails.modelId)||"").replace(/^direct\\//,"");'
    'var __mt=!!(h&&Array.isArray(h.parameters)&&h.parameters.some(function(__x){return __x&&__x.id==="__cd_text_only"}));'
    'globalThis.__cdCurTextOnly=__mt;'
    "if(__mk){__dbv[__mk]=__mt}"
    "}"
    "}catch(__e){}})()"
    ",/*[CD2-ENABLEIMAGES]*/enableImageFiles:"
)
A_INJECT = "ipe({" + A_TAIL

# ---------------------------------------------------------------
# 注入 2：Vj 三处调用点内联过滤 vision（读全局布尔 __cdCurTextOnly）
# ---------------------------------------------------------------
B_START = "/*[CD2-VISIONHIDE-VJ]*/"

def make_vj_inject(var_name):
    return (
        "customSubagents:(" + B_START + "function(){try{"
        'var __to=(typeof globalThis!=="undefined")&&!!globalThis.__cdCurTextOnly;'
        'var __arr=' + var_name + ';'
        "if(!__to&&Array.isArray(__arr)){"
        'return __arr.filter(function(__s){return !(__s&&__s.name==="vision")})'
        "}"
        "return __arr"
        "}catch(__e){return " + var_name + "}})()"
    )

B1_PREFIX = "u=Vj({customSubagents:G,"
B2_PREFIX = "E=Vj({customSubagents:o,"
B3_PREFIX = "f=Vj({customSubagents:o,"

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

# 注入 1
if A_START in src:
    ps = src.find(A_START)
    pe = src.find("/*[CD2-ENABLEIMAGES]*/enableImageFiles:", ps)
    if pe < 0:
        print("[patch-d7k] ERROR: ENABLEIMAGES anchor not found after marker")
        sys.exit(1)
    if src[ps:ps + len(A_TAIL)] == A_TAIL:
        print("[patch-d7k] injection 1 up-to-date, skip")
    else:
        if BACKUP:
            os.makedirs(BACKUP, exist_ok=True)
            shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7k"))
        src = src[:ps] + A_TAIL + src[pe + len("/*[CD2-ENABLEIMAGES]*/enableImageFiles:"):]
        print("[patch-d7k] injection 1 repaired")
else:
    if src.count(A_ANCHOR) != 1:
        print(f"[patch-d7k] ERROR: anchor 1 not unique ({src.count(A_ANCHOR)})")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7k"))
    src = src.replace(A_ANCHOR, A_INJECT, 1)
    print("[patch-d7k] injection 1 applied (xpe.run textOnly state)")

# 注入 2（三处调用点）
for label, prefix, var_name in (("B1", B1_PREFIX, "G"), ("B2", B2_PREFIX, "o"), ("B3", B3_PREFIX, "o")):
    inject = make_vj_inject(var_name)
    old = "customSubagents:" + var_name + ","
    call_prefix = prefix[:prefix.index("({") + 2]  # 例如 "u=Vj({"
    done_marker = call_prefix + inject
    if done_marker in src:
        print(f"[patch-d7k] injection 2 {label} up-to-date, skip")
        continue
    if src.count(prefix) != 1:
        print(f"[patch-d7k] ERROR: {label} anchor not unique ({src.count(prefix)})")
        sys.exit(1)
    if not prefix.endswith(old):
        print(f"[patch-d7k] ERROR: {label} prefix does not end with {old!r}")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7k"))
    p = src.find(prefix)
    src = src[:p] + prefix[:-len(old)] + inject + "," + src[p + len(prefix):]
    print(f"[patch-d7k] injection 2 {label} applied (Vj vision filter @ {prefix[:24]}…)")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d7k] done")
