#!/usr/bin/env python3
"""Direct2 patch-d7c: textOnly 模型 —— 扩展侧触发原生"图片路径文本"机制。

运行时探针已证明：渲染进程请求不带 messages/图片（只有 conversationId），
"剥字节留路径"只能在扩展侧完成。而 Cursor 原生已有该机制，只是被配置项
`enableImageFiles` 门控（默认 false）：
  - TH（createAgentTurn 内的消息组装函数）在 `r.enableImageFiles` 为真时，
    会为每张用户图计算 imageFilePath（原路径或拷入 projectFolder/assets 的
    路径）并随消息对象以 imageFilePaths 返回；
  - createAgentTurn 随后把 imageFilePaths 拼成 `<image_files>` 文本块追加到
    用户消息 content（模型拿到路径文本后可用 Read 工具自行读图）。

请求的 modelParameters（含 renderer patch-d7a 注入的 `__cd_text_only` 标记）
在 xpe.run 里经 resolveModel 得到 h.parameters。本 patch 做两处注入：
  1) xpe.run 构造 Vae 的 options 时，按 h.parameters 是否含标记传
     enableImageFiles:true（Vae 的 this.config={...默认...,...e} 会采纳）；
  2) ipe() 的返回对象传播该字段（ipe 不展开输入，需显式透传）。
无标记（官方模型 / vision direct 模型 / 子代理）→ enableImageFiles 保持
默认 false，行为不变。图片字节仍由 patch-d7b 在 Ume 改写器里剥掉。

幂等: [CD2-ENABLEIMAGES]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-ENABLEIMAGES]"

# 注入 1：xpe.run 的 ipe 输入（h 此时在作用域内）
ANCHOR1 = "ipe({modelId:h.modelDetails.modelId,"
INJECT1 = (
    "ipe({/*" + MARK + "*/enableImageFiles:!!(h&&Array.isArray(h.parameters)&&"
    "h.parameters.some(function(__x){return __x&&__x.id===\"__cd_text_only\"})),"
    "modelId:h.modelDetails.modelId,"
)

# 注入 2：ipe() 返回对象透传（ipe 的入参名是 e）
ANCHOR2 = "backgroundSummarizationProps:spe}"
INJECT2 = "backgroundSummarizationProps:spe,enableImageFiles:!!(e&&e.enableImageFiles)}"

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d7c] already applied, skip")
    sys.exit(0)
if src.count(ANCHOR1) != 1 or src.count(ANCHOR2) != 1:
    print(f"[patch-d7c] ERROR: anchors not unique ({src.count(ANCHOR1)}/{src.count(ANCHOR2)})")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7c"))
src = src.replace(ANCHOR1, INJECT1, 1)
src = src.replace(ANCHOR2, INJECT2, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d7c] enableImageFiles marker->config injected (extension xpe.run/ipe)")
