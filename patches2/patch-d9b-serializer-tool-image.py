#!/usr/bin/env python3
"""Direct2 patch-d9b: openai-compatible serializer —— 工具结果图片 → 后续 user(image_url)。

根因（已核实，2026-08，v2 定位到真实丢失环节）：
  direct/ 链路绕过 Cursor 云端（aiserver.v1 protobuf，原生支持工具结果图片），
  改走 @ai-sdk/openai-compatible provider 直连自定义端点。图片丢失链条：

    1) 工具执行器（@2877321）把 Read 读图结果构造成 tool-result part：
       `result` 只含文本（"Read image file: ..."）、
       `experimental_content` 保留完整 content 数组（text + 图片 base64）；
    2) AI SDK streamText 内部消息转换（@1405351）把每个 tool-result part 的
       `experimental_content` **改名为 `content`** 字段
       （`content:e.experimental_content`）—— 图片并未丢失，只是换了字段名；
    3) openai-compatible 序列化器 `case"tool"` 只读 `e.result` 拼字符串，
       既不读 `e.experimental_content` 也不读 `e.content` → 图片在最后一跳被丢。
       这正是 v1 日志 `expC=none` 的真相：不是图片没保留，而是字段已被改名。

  上游（opencode.ai/zen/go/v1）实测：
    - tool 消息 content 数组带 image_url → 400 `text is not set`（不支持）；
    - tool(text) + 紧随其后的 user(image_url) → 200，模型正确识别图片内容。

修复（方案 1 —— 只改 serializer，不动 Cursor 原版 tool-result builder）：
  在 `case"tool"` 正常 push tool 消息之后，从工具结果部件上取图片：
    `e.experimental_content`（AI SDK 原始字段）优先，
    `e.content`（streamText 转换后的改名字段）兜底；
  若含 `{type:"image", data, mimeType}` 部件 → 转成 `data:` URL（兼容
  `data:image/...;base64,` 前缀与裸 base64 两种形态）→ 追加一条
  `{role:"user", content:[{type:"text",text:"[image attached from tool result]"},...image_url parts]}`
  到消息数组 r。
  对 textOnly 模型：该 user 消息的图片会被 patch-d7b Ume 改写器剥掉（行为不变）；
  对视觉模型（mimo 子代理等）：图片直接送达模型。

幂等: [CD2-TOOLIMG2]（v2：已打的 v1 注入自动原地升级，无需先反向）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-TOOLIMG2]"

# 图片字段探测：experimental_content 优先，content（streamText 改名后）兜底
IMGPICK = "var __ec9=e.experimental_content;if(!Array.isArray(__ec9)&&Array.isArray(e.content))__ec9=e.content;"

OLD = (
    'case"tool":for(const e of i)t?r.push({role:"function",name:e.toolName,content:'
    '"string"==typeof e.result?e.result:JSON.stringify(e.result)}):'
    'r.push({role:"tool",tool_call_id:e.toolCallId,content:'
    '"string"==typeof e.result?e.result:JSON.stringify(e.result)});break;'
)

NEW = (
    'case"tool":for(const e of i){'
    'var __c9="string"==typeof e.result?e.result:JSON.stringify(e.result);'
    'if(t)r.push({role:"function",name:e.toolName,content:__c9});else{'
    'r.push({role:"tool",tool_call_id:e.toolCallId,content:__c9});'
    '/*' + MARK + '*/try{'
    + IMGPICK +
    'if(Array.isArray(__ec9)){var __im9=[],__p9,__u9,__d9;'
    'for(var __k9=0;__k9<__ec9.length;__k9++){__p9=__ec9[__k9];'
    'if(__p9&&__p9.type==="image"){__u9=null;try{'
    'if(typeof __p9.image==="string"&&__p9.image.indexOf("data:")===0)__u9=__p9.image;'
    'else if(typeof __p9.data==="string"&&__p9.data.indexOf("data:")===0)__u9=__p9.data;'
    'else if(typeof __p9.data==="string")__u9="data:"+(__p9.mimeType||"image/png")+";base64,"+__p9.data;'
    'else if(__p9.data&&typeof __p9.data==="object")__u9="data:"+(__p9.mimeType||"image/png")+";base64,"+Gt(__p9.data);'
    'else if(__p9.image)__u9="data:"+(__p9.mimeType||"image/png")+";base64,"+Gt(__p9.image)'
    '}catch(__e9){__u9=null}'
    'if(__u9)__im9.push({type:"image_url",image_url:{url:__u9}})}}'
    'if(__im9.length)r.push({role:"user",content:[{type:"text",text:"[image attached from tool result]"},...__im9]})'
    '}}catch(__z9){}}'
    '}break;'
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

def backup():
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d9b"))

if IMGPICK in src:
    print("[patch-d9b] already applied (v2), skip")
    sys.exit(0)

if MARK in src:
    # v1 已注入 → 原地升级：把裸 experimental_content 探测换成 v2 双字段探测
    anchor = "var __ec9=e.experimental_content;"
    if src.count(anchor) != 1:
        print(f"[patch-d9b] ERROR: v1 upgrade anchor not unique ({src.count(anchor)})")
        sys.exit(1)
    backup()
    src = src.replace(anchor, IMGPICK, 1)
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d9b] upgraded v1 -> v2 (experimental_content + content fallback)")
    sys.exit(0)

# 全新注入
if src.count(OLD) != 1:
    print(f"[patch-d9b] ERROR: anchor not unique ({src.count(OLD)})")
    sys.exit(1)
backup()
src = src.replace(OLD, NEW, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d9b] v2 injected (tool-result images -> following user message)")
