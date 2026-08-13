#!/usr/bin/env python3
"""Direct2 patch-d7b: 扩展 Ume 请求体改写器 —— textOnly 模型图片过滤。

在 Ume fetch 改写器【开头】（patch-d5e 的 reasoning 分支之前）注入：
  请求体 e + 参数列表 n 已就绪。判定"本请求属于 textOnly 模型"：
    a) 参数带 `__cd_text_only` 标记（renderer patch-d7a 在首请求注入）→ 剥；
    b) 会话记忆（globalThis.__cdTextOnlyModels，1 小时过期）：textOnly 是
       模型静态属性，某模型带标记出现过即记下 model id；后续工具轮请求
       （agent loop 内部重建、参数为空，但 e.model 相同）同样剥图 ——
       否则转存的历史消息（含用户图）会在第二轮被重新序列化成 image_url，
       上游严格校验 schema 直接 400（NonRetriableError）。
  命中后：
    1. 遍历 e.messages（防御 e.input，responses 格式）：
       - content 为数组 → 滤掉 type ∈ {image_url, image, input_image, output_image}
         的部件（用户图的字节在此被丢弃；patch-d7c 已让 Cursor 原生把路径拼进
         <image_files> 文本块，模型靠路径文本 + Read 工具读图）；
       - 剥完若 content 为空数组（纯图消息无文本部件）→ 补一个文本占位，
         避免上游 400；
       - role ∈ {tool, function, function_call_output} 且 content 为字符串 →
         JSON.parse → content[] 里滤掉 type ∈ {image, image_url, input_image,
         output_image} 的项 → 重新 stringify（MCP 工具返回图 = base64 藏在
         JSON 串里，直接丢弃图片参数，符合"图片参数直接丢弃"）；剥空同样补占位。
    2. 处理完把 __cd_text_only 从参数列表移除（与 patch-d5e 清理同风格）。
    3. 记录 <image_files> 路径到会话记忆（供 patch-d7e 子代理读图注入）：
       - 请求含 <image_files> 文本部件 → 解析 `N. path` 行 →
         globalThis.__cdTextOnlyModels[model]={ts,paths:[...]}（刷新 ts）；
       - 请求无 <image_files> 块且无 assistant tool_calls（新对话，非工具轮）→
         删除该模型记忆的 paths（防跨会话串图）。子代理请求自带注入的块 → 刷新。
  无标记且无记忆（官方模型 / vision direct 模型 / 子代理）→ 完全不动。
  ② generate_image（文本路径）、③ READ_FILE_V2（Cursor 已剥）不在本 patch 范围。

依赖：patch-d5e 已注入（锚点是 d5e 的产物）。本 patch 采用"区域自替换"：
从 `function(e,t,n,r,o,s=!1){` 到 `/*[CD2-REASON]*/` 之间的旧注入会被整体
替换（旧版含文件日志的注入会被清掉）。幂等: [CD2-EXTIMG]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-EXTIMG]"
START = "function(e,t,n,r,o,s=!1){"
END = "/*[CD2-REASON]*/"

# __has: 本请求参数带 __cd_text_only 标记（renderer d7a 在首请求注入）。
# __mem: 会话记忆 —— textOnly 是模型静态属性：一旦某模型带标记出现过，
#        后续工具轮（agent loop 内部重建的请求，参数为空）按 model id 同样剥图，
#        避免转存的历史消息（含用户图）在第二轮被重新序列化成 image_url 导致上游 400。
#        记忆 1 小时过期，每次带标记的请求都会刷新；不同模型互不影响。
INJECT = (
    "/*" + MARK + "*/(function(){try{"
    'var __has=!1,__vis="";'
    'if(n&&Array.isArray(n)){for(var __i0=0;__i0<n.length;__i0++){'
    'if(n[__i0]&&n[__i0].id==="__cd_text_only"){__has=!0}'
    'else if(n[__i0]&&n[__i0].id==="__cd_vision_model"){__vis=String(n[__i0].value||"")}}}'
    'var __model=(e&&e.model)||"";'
    'var __mem=!1;'
    'if(!__has){try{'
    'var __db=(typeof globalThis!=="undefined")?globalThis.__cdTextOnlyModels:null;'
    'if(__db&&__model&&__db[__model]){'
    'var __rec=__db[__model];'
    'var __tsv=typeof __rec==="object"?(__rec.ts||0):(typeof __rec==="number"?__rec:0);'
    'if(__tsv&&Date.now()-__tsv<3600000){__mem=!0}else{try{delete __db[__model]}catch(__d2){}}}'
    '}catch(__m0){}}'
    'if(__has||__mem){'
    'if(__has&&__model){try{var __db2=(typeof globalThis!=="undefined")?(globalThis.__cdTextOnlyModels=globalThis.__cdTextOnlyModels||{}):null;'
    'if(__db2){var __prev=__db2[__model]||{};__db2[__model]={ts:Date.now(),paths:__prev&&__prev.paths?__prev.paths:void 0,vision:__vis||(__prev&&__prev.vision?__prev.vision:void 0)}}'
    '}catch(__m1){}}'
    'var __msgs=(e&&Array.isArray(e.messages))?e.messages:((e&&Array.isArray(e.input))?e.input:null);'
    'if(__msgs){'
    'for(var __m=0;__m<__msgs.length;__m++){'
    'var __msg=__msgs[__m];'
    'if(!__msg)continue;'
    'if(Array.isArray(__msg.content)){'
    'var __nc=[],__changed=!1;'
    'for(var __p=0;__p<__msg.content.length;__p++){'
    'var __part=__msg.content[__p];'
    'if(__part&&(__part.type==="image_url"||__part.type==="image"||__part.type==="input_image"||__part.type==="output_image")){__changed=!0}'
    'else __nc.push(__part);}'
    'if(__changed){'
    'if(__nc.length===0)__nc.push({type:"text",text:"[image omitted: current model is text-only and does not accept image input]"});'
    '__msg.content=__nc;}}'
    'else if(typeof __msg.content==="string"&&(__msg.role==="tool"||__msg.role==="function"||__msg.role==="function_call_output")){'
    'try{'
    'var __parsed=JSON.parse(__msg.content);'
    'if(__parsed&&typeof __parsed==="object"&&Array.isArray(__parsed.content)){'
    'var __n2=[],__ch2=!1;'
    'for(var __q=0;__q<__parsed.content.length;__q++){'
    'var __it=__parsed.content[__q];'
    'if(__it&&(__it.type==="image"||__it.type==="image_url"||__it.type==="input_image"||__it.type==="output_image")){__ch2=!0}'
    'else __n2.push(__it);}'
    'if(__ch2){'
    'if(__n2.length===0)__n2.push({type:"text",text:"[image omitted]"});'
    'var __nobj={};for(var __key in __parsed){if(__key==="content")continue;__nobj[__key]=__parsed[__key]}'
    '__nobj.content=__n2;'
    '__msg.content=JSON.stringify(__nobj);}'
    '}'
    '}catch(__pe){}'
    '}'
    '}}'
    'if(__model&&__msgs){'
    'var __foundBlock=!1,__ps=[];'
    'for(var __bi=0;__bi<__msgs.length;__bi++){'
    'var __bm=__msgs[__bi];'
    'if(!__bm||!Array.isArray(__bm.content))continue;'
    'for(var __bj=0;__bj<__bm.content.length;__bj++){'
    'var __bp=__bm.content[__bj];'
    'if(__bp&&__bp.type==="text"&&typeof __bp.text==="string"&&__bp.text.indexOf("<image_files>")>=0){'
    '__foundBlock=!0;'
    'var __arr=__bp.text.split("\\n");'
    'for(var __bk=0;__bk<__arr.length;__bk++){'
    'var __mm=/^\\s*\\d+\\.\\s+(.+?)\\s*$/.exec(__arr[__bk]);'
    'if(__mm&&__mm[1]&&__mm[1].trim())__ps.push(__mm[1].trim());'
    '}'
    '}'
    '}'
    '}'
    'if(__foundBlock&&__ps.length>0){'
    'try{var __db3=(typeof globalThis!=="undefined")?(globalThis.__cdTextOnlyModels=globalThis.__cdTextOnlyModels||{}):null;'
    'if(__db3){var __old3=__db3[__model]||{};__db3[__model]={ts:Date.now(),paths:__ps,vision:__vis||(__old3&&__old3.vision?__old3.vision:void 0)}}}catch(__m3){}'
    '}else if(!__foundBlock){'
    'var __hasToolCall=!1;'
    'for(var __bt=0;__bt<__msgs.length;__bt++){'
    'var __tm=__msgs[__bt];'
    'if(__tm&&(__tm.role==="assistant"||__tm.role==="function")&&__tm.tool_calls&&__tm.tool_calls.length>0){__hasToolCall=!0;break}'
    '}'
    'if(!__hasToolCall){'
    'try{var __db4=(typeof globalThis!=="undefined")?globalThis.__cdTextOnlyModels:null;'
    'if(__db4&&__db4[__model]){try{delete __db4[__model].paths}catch(__d4){}}}catch(__m4){}'
    '}'
    '}'
    '}'
    'if(n&&Array.isArray(n)){for(var __r=n.length-1;__r>=0;__r--){'
    'if(n[__r]&&(n[__r].id==="__cd_text_only"||n[__r].id==="__cd_vision_model"))n.splice(__r,1)}}'
    '}'
    "}catch(__e8){}})();"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if src.count(START) != 1:
    print(f"[patch-d7b] ERROR: d5e head {START} not found/unique ({src.count(START)})")
    sys.exit(1)
if src.count(END) != 1:
    print(f"[patch-d7b] ERROR: d5e marker {END} not found/unique ({src.count(END)})")
    sys.exit(1)
ps, pe = src.find(START), src.find(END)
region = src[ps:pe]
new_region = START + INJECT
if region == new_region:
    print("[patch-d7b] already up-to-date, skip")
    sys.exit(0)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7b"))
src = src[:ps] + new_region + src[pe:]
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d7b] extension Ume image filter updated (textOnly)")
