#!/usr/bin/env python3
"""Direct2 patch-d9c (可选调试补丁, v3): 两处探针，按需打。

探针 1 [CD2-DEBUGLOG] — openai-compatible serializer：记录每条 tool 消息：
  tool=Read resultType=string resultLen=NNN expC=[...] contC=["text","image"]
  字段说明（patch-d9b v2 根因）：
    expC  = e.experimental_content —— AI SDK 原始字段（工具执行器保留图片的地方）
    contC = e.content 的 part 类型数组 —— AI SDK streamText 消息转换把
            experimental_content 改名成 content 后的形态；["text","image"]
            即图片在此字段上（patch-d9b v2 正是读这里）。

探针 2 [CD2-UMEBODY] — Ume fetch 改写器内层（d5e 之后，请求体最后一站）：
  记录每个 direct/ 请求体 model 与消息结构（role + part 类型，image 部件带 !）：
    UMEBODY model=mimo-v2.5 system=[text] | user=[text,image_url!]
  用于确认子代理请求是否走 Ume 链路、图片部件是否到达上游。

日志统一写到 `<平台日志目录>/CursorDirect2/cd2-serializer.log`
（mac: `~/Library/Application Support/CursorDirect2/`；Windows: `%APPDATA%\CursorDirect2\`）。

用法（按需）：
  python3 patches2/patch-d9c-debug-log.py <EXT_MAIN>
  重启 app → 复现问题 → 看 cd2-serializer.log → 移除：
  （重新运行 patch-direct2.sh 会重建 bundle，或手动反向替换）

只写文件、不改请求结构、无副作用；不加入 patch-direct2.sh 默认链。
幂等: [CD2-DEBUGLOG] + [CD2-UMEBODY]（已打的旧版探针自动原地升级）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-DEBUGLOG]"
# 锚点：d9b 注入的 try 块开头（若 d9b 未打则用原 serializer 的 case"tool" 锚点）
ANCHOR_A = '/*[CD2-TOOLIMG2]*/try{'
ANCHOR_B = 'case"tool":for(const e of i){'

LOG_LINE = (
    'new Date().toISOString()+" tool="+e.toolName+" resultType="+(typeof e.result)'
    '+" resultLen="+(typeof e.result==="string"?e.result.length:(e.result?JSON.stringify(e.result).length:0))'
    '+" expC="+(e.experimental_content?JSON.stringify(e.experimental_content).slice(0,400):"none")'
    '+" contC="+(Array.isArray(e.content)?JSON.stringify(e.content.map(function(__p){return(__p&&__p.type)||"?"})).slice(0,200):(e.content?"nonarray:"+typeof e.content:"none"))'
    '+"\\n"'
)

PROBE = (
    '/*' + MARK + '*/try{'
    'var __logf=(typeof process!=="undefined"&&process.env)?((process.env.APPDATA||(process.env.HOME+"/Library/Application Support"))+"/CursorDirect2/cd2-serializer.log"):"";'
    'var __fsl=(typeof process!=="undefined"&&process.getBuiltinModule)?process.getBuiltinModule("fs"):null;'
    'if(__logf&&__fsl){try{__fsl.appendFileSync(__logf,' + LOG_LINE + ')}catch(__ff2){}}'
    '}catch(__fl2){}'
)

# ---------------- 探针 2：Ume 请求体 dump（d5e 之后） ----------------
UMARK = "[CD2-UMEBODY]"
UANCHOR = '/*[CD2-REASON]*/(function(){try{if(!(n||[]).some'

UPROBE = (
    '/*' + UMARK + '*/(function(){try{'
    'var __ub=(e&&e.model)||"";'
    'var __umsgs=(e&&Array.isArray(e.messages))?e.messages:((e&&Array.isArray(e.input))?e.input:null);'
    'var __udesc="";'
    'if(__umsgs){var __uroles=[];'
    'for(var __ui=0;__ui<__umsgs.length;__ui++){var __um=__umsgs[__ui];'
    'if(!__um){__uroles.push("null");continue}'
    'var __uc=__um.content,__upt="";'
    'if(Array.isArray(__uc)){var __pt=[];'
    'for(var __pp=0;__pp<__uc.length;__pp++){var __p2=__uc[__pp],__t2=__p2&&__p2.type||"?";'
    'if(__t2==="image_url"||__t2==="image"||__t2==="input_image"||__t2==="output_image"){__pt.push(__t2+"!")}'
    'else{__pt.push(__t2)}}'
    '__upt="["+__pt.join(",")+"]"}'
    'else if(typeof __uc==="string"){__upt="str:"+__uc.length}'
    '__uroles.push((__um.role||"?")+"="+__upt)}'
    '__udesc=__uroles.join(" | ")}'
    'var __logf2=(typeof process!=="undefined"&&process.env)?((process.env.APPDATA||(process.env.HOME+"/Library/Application Support"))+"/CursorDirect2/cd2-serializer.log"):"";'
    'var __fsl2=(typeof process!=="undefined"&&process.getBuiltinModule)?process.getBuiltinModule("fs"):null;'
    'if(__logf2&&__fsl2){try{__fsl2.appendFileSync(__logf2,new Date().toISOString()+" UMEBODY model="+__ub+" "+__udesc+"\\n")}catch(__z1){}}'
    '}catch(__z2){}})();'
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

def backup():
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d9c"))

def write(new_src):
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(new_src)

# ---------------- 探针 1：serializer tool 日志 ----------------
if MARK in src:
    ps = src.find("/*" + MARK + "*/try{")
    if ps < 0:
        print("[patch-d9c] ERROR: marker found but probe start not found")
        sys.exit(1)
    pe = src.find('}catch(__fl2){}', ps)
    if pe < 0:
        print("[patch-d9c] ERROR: probe end not found")
        sys.exit(1)
    old_block = src[ps:pe + len('}catch(__fl2){}')]
    if old_block != PROBE:
        backup()
        src = src[:ps] + PROBE + src[pe + len('}catch(__fl2){}'):]
        print("[patch-d9c] serializer probe upgraded")
else:
    anchor_pair = None
    if src.count(ANCHOR_A) == 1:
        anchor_pair = (ANCHOR_A, ANCHOR_A + PROBE)
    elif src.count(ANCHOR_B) == 1:
        anchor_pair = (ANCHOR_B, 'case"tool":for(const e of i){' + PROBE)
    if anchor_pair:
        anchor, inject = anchor_pair
        backup()
        src = src.replace(anchor, inject, 1)
        print("[patch-d9c] serializer probe injected")
    else:
        print(f"[patch-d9c] ERROR: no serializer anchor (A={src.count(ANCHOR_A)} B={src.count(ANCHOR_B)})")
        sys.exit(1)

# ---------------- 探针 2：Ume 请求体 dump ----------------
if UMARK in src:
    ps = src.find("/*" + UMARK + "*/")
    pe = src.find('}catch(__z2){}})();', ps)
    if pe < 0:
        print("[patch-d9c] ERROR: ume probe end not found")
        sys.exit(1)
    old_block = src[ps:pe + len('}catch(__z2){}})();')]
    if old_block != UPROBE:
        backup()
        src = src[:ps] + UPROBE + src[pe + len('}catch(__z2){}})();'):]
        print("[patch-d9c] ume probe upgraded")
else:
    if src.count(UANCHOR) != 1:
        print(f"[patch-d9c] ERROR: ume anchor not unique ({src.count(UANCHOR)})")
        sys.exit(1)
    backup()
    src = src.replace(UANCHOR, UPROBE + UANCHOR, 1)
    print("[patch-d9c] ume body probe injected")

write(src)
print("[patch-d9c] done")
