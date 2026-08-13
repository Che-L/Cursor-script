#!/usr/bin/env python3
"""Direct2 patch-d7g: vision 子代理模型绑定 —— 在 i5（子代理模型解析，client/server 共用）返回处注入。

方案（patch-d7h 注册的专属 vision 子代理）：主 Agent（textOnly）带图时，
patch-d7b 已把 <image_files> 路径记入会话记忆（globalThis.__cdTextOnlyModels[model]
= {ts, paths, vision}；vision 来自 renderer patch-d7a 注入的 __cd_vision_model
参数，值为配置 defaultVisionModel）。

本 patch 在 i5 的返回处把 `resolvedModelId:C` 替换为
`resolvedModelId:(IIFE)`：**仅当子代理类型 _ === "vision"**（i5 里解析出的
effective 子代理类型名）且父模型 i.modelName（剥 direct/ 前缀）命中记忆、
记忆有 vision（1h 内）时：
  1. resolvedModelId 覆盖为 vision 模型（保持 C 原有的 direct/ 前缀形态）——
     **不再要求记忆里有 paths**（v2）：无工作区导致无 <image_files> 路径块时
     也要保证 vision 子代理跑在视觉模型上，避免它继承纯文本父模型后看不到图；
  2. 记忆里有 paths 时，把 <image_files> 路径块追加到子代理任务 prompt
     （n.prompt，rawArgs 的同一对象，client-side 与 server-side 两条 spawn
     路径都消费它）—— vision 子代理据此用 read_file 工具读图；
  3. 每次覆盖时向 n.prompt 追加（去重）一条 [vision-rule] 硬指令：禁止再使用
     Task/Subagent 工具派生任何子代理（与 patch-d7j 双重防环）。

关键边界：只对**我们自己的 vision 子代理**生效；explore / generalPurpose 等
别人的子代理一律不换模型、不注路径（不拦截）。未配置 defaultVisionModel
（记忆无 vision）→ 完全不动。

注意：锚点只含 `resolvedModelId:C,subagentIdToResume:h`（不包含 `return{` 前缀），
避免把 i5 的 return 对象头吞掉。

幂等: [CD2-SUBVISION]（区域自替换）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-SUBVISION]"
START = "/*" + MARK + "*/"
END = ",subagentIdToResume:h"

OVER = (
    "resolvedModelId:(function(){try{"
    'if(_!=="vision"){return C}'
    'var __g=(typeof globalThis!=="undefined")?globalThis.__cdTextOnlyModels:null;'
    'if(__g&&i&&i.modelName){'
    'var __rec=__g[String(i.modelName).replace(/^direct\\//,"")];'
    'if(__rec&&typeof __rec.vision==="string"&&__rec.vision){'
    'var __tv=__rec.ts||0;'
    'if(__tv&&Date.now()-__tv<3600000){'
    'var __cc=String(C),__vm2=__rec.vision;'
    'var __nv=__cc.indexOf("direct/")===0?"direct/"+__vm2:__vm2;'
    'if(n&&typeof n==="object"&&typeof n.prompt==="string"){'
    'var __p2=String(n.prompt);'
    'if(__rec.paths&&__rec.paths.length>0&&__p2.indexOf("<image_files>")<0){'
    'var __l2=[];'
    'for(var __j2=0;__j2<__rec.paths.length;__j2++)__l2.push((__j2+1)+". "+__rec.paths[__j2]);'
    '__p2=__p2+"\\n\\n<image_files>\\nThe following images were provided by the user and saved to the workspace for future use:\\n"+__l2.join("\\n")+"\\n\\nThese images were provided to the parent agent; read them with the read_file tool if you need their content.\\n</image_files>";'
    '}'
    'if(__p2.indexOf("[vision-rule]")<0)__p2=__p2+"\\n\\n[vision-rule] You must not use the Task/Subagent tool or spawn any subagent. If you cannot see the image or no image path is available, state that clearly and return.";'
    'n.prompt=__p2;'
    '}'
    'return __nv;'
    '}'
    '}'
    '}'
    'return C;'
    "}catch(__e9){return C}})()"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if src.count(END) != 1:
    print(f"[patch-d7g] ERROR: end anchor not unique ({src.count(END)})")
    sys.exit(1)
if START in src:
    ps = src.find(START)
    pe = src.find(END, ps)
    if pe < 0:
        print("[patch-d7g] ERROR: end anchor not found after old injection")
        sys.exit(1)
    new_region = START + OVER
    if src[ps:pe] == new_region:
        print("[patch-d7g] already up-to-date, skip")
        sys.exit(0)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7g"))
    src = src[:ps] + new_region + src[pe:]
    print("[patch-d7g] injection replaced")
else:
    anchor = "resolvedModelId:C" + END
    if src.count(anchor) != 1:
        print(f"[patch-d7g] ERROR: anchor not unique ({src.count(anchor)})")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7g"))
    src = src.replace(anchor, START + OVER + END, 1)
    print("[patch-d7g] injection applied")
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
