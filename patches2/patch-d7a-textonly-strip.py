#!/usr/bin/env python3
"""Direct2 patch-d7a: textOnly 模型 —— 渲染进程注入 `__cd_text_only` 标记（v3）。

v3（2026-08 双供应商，name/id 分离）：条目解析统一走 patch-d5c 暂存的
window.__cd2Cur（不再自己按 modelId 匹配，避免同 id 多配置歧义）：
  - 条目 textOnly===true → 注入 {id:"__cd_text_only",value:"1"}
    （与 __cd_direct/reasoning 同通道，供扩展 patch-d7c/d7b 用）；
  - 同时注入 {id:"__cd_vision_model",value:defaultVisionModel 的 name}
    （patch-d7g 据此把 vision 子代理路由到视觉模型，name 会在下一跳
    run() → d5c 按 name 再解析出真实 provider/key）。
非 textOnly 模型（含官方模型）完全不注入。

依赖：patch-d5c 已注入（锚点是 d5c 的产物 `/*[CD2-STRIP]*/`）与 patch-d6
（__cd2Cfg）。区域自替换，可安全升级旧注入。幂等: [CD2-TEXTONLY]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-TEXTONLY]"
START = "/*[CD2-STRIP]*/"
END = "const u=await this.getLocalAgentProviderConfig(i,l)"

INJECT = (
    "/*" + MARK + "*/(function(){try{"
    'var __tentry=window.__cd2Cur||null;'
    'if(__tentry&&__tentry.textOnly===true){'
    'var __tp=null;'
    'try{__tp=l.requestedModel.parameters||(l.requestedModel.parameters=[])}catch(__tpe){}'
    'if(__tp){var __tf=!1;for(var __tj=0;__tj<__tp.length;__tj++){'
    'if(__tp[__tj]&&__tp[__tj].id==="__cd_text_only"){__tf=!0;break}}'
    'if(!__tf)__tp.push({id:"__cd_text_only",value:"1"});'
    'var __vv="";'
    'try{var __c2=window.__cd2Cfg?window.__cd2Cfg():null;'
    'if(__c2&&__c2.defaultVisionModel)__vv=String(__c2.defaultVisionModel)}catch(__tv){}'
    'var __vf=!1;for(var __vk=0;__vk<__tp.length;__vk++){'
    'if(__tp[__vk]&&__tp[__vk].id==="__cd_vision_model"){__vf=!0;break}}'
    'if(!__vf&&__vv)__tp.push({id:"__cd_vision_model",value:__vv});'
    '}'
    '}'
    "}catch(__t7e){}})();\n"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if src.count(START) != 1:
    print(f"[patch-d7a] ERROR: d5c marker {START} not found/unique ({src.count(START)})")
    sys.exit(1)
if src.count(END) != 1:
    print(f"[patch-d7a] ERROR: anchor {END} not found/unique ({src.count(END)})")
    sys.exit(1)
ps, pe = src.find(START), src.find(END)
region = src[ps:pe]
new_region = START + INJECT
if region == new_region:
    print("[patch-d7a] already up-to-date, skip")
    sys.exit(0)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d7a"))
src = src[:ps] + new_region + src[pe:]
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d7a] __cd_text_only/__cd_vision_model inject updated v3 (workbench)")
