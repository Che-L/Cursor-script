#!/usr/bin/env python3
"""Direct2 patch-d0: 强制渲染进程加载 desktop.main 而非 glass.main。

背景（Windows 2026-08 构建 3.15.6 实测）：
  Cursor 新版渲染进程同时打包 `workbench.desktop.main.js` 与
  `workbench.glass.main.js` 两个 bundle；electron-sandbox 的
  `workbench.js` 入口按窗口配置 `glass===true` 决定加载哪个：
      v.load("vs/workbench/workbench.desktop.main",{
        resolveEsModule:function(i){return i.glass===!0?
          "vs/workbench/workbench.glass.main":"vs/workbench/workbench.desktop.main"}})
  当 glass 为真时加载的是未补丁的 glass bundle —— 所有针对 desktop
  bundle 的渲染进程补丁（d1/d2/d4/d5c/d7a/d10/d11/d12...）全部失效
  （注入全局 undefined、无异常，工作台正常挂载）。

本 patch：把 resolveEsModule 强制改写为恒返回 desktop.main（已补丁
  bundle），使 fork 的渲染补丁全部生效。glass 只在 bundle 选择时被
  绕过；其余 glass 分支（启动 splash 样式等）保持原样，仅外观差异。

幂等: [CD2-FORCE-DESKTOP]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-FORCE-DESKTOP]"
ANCHOR = ('resolveEsModule:function(i){return i.glass===!0?'
          '"vs/workbench/workbench.glass.main":"vs/workbench/workbench.desktop.main"')
INJECT = 'resolveEsModule:function(i){/*' + MARK + '*/return "vs/workbench/workbench.desktop.main"'

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d0] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d0] ERROR: resolveEsModule anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d0] ERROR: anchor not unique ({src.count(ANCHOR)} occurrences)")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.sandbox.pre-d0"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d0] renderer forced to workbench.desktop.main (glass bypassed)")
