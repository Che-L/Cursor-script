#!/usr/bin/env python3
"""Direct2 patch-d14: 运行时强制 isGlass=false，glass 分支全部走 desktop 逻辑。

背景（Windows 2026-08 构建 3.15.6 实测，配合 patch-d0）：
  patch-d0 强制加载 desktop.main bundle，但运行时 `isGlass` 标志仍由
  窗口创建时的 `configuration.glass` 决定 —— Agent（glass）窗口里
  isGlass===true，于是所有 `glass.*` 命令调用（glass.newAgent /
  glass.settings / glass.openBrowserTab ...）在 desktop bundle 里
  "command not found"，导致：
     - 点"新建 Agent"报 `composer.newAgentChat: command 'glass.newAgent' not found`
     - Agent 窗口打不开
     - 设置/浏览器标签等 glass 入口全部失效
  应用处于"desktop UI + glass 运行时标志"的半吊子状态。

本 patch：把 WorkbenchEnvironmentService.isGlass 的 getter 恒置为
  false，使渲染进程内所有 isGlass 分支统一走 desktop 逻辑（composer
  newAgentChat 会走 createComposer 桌面路径、glass.settings 等命令不再
  被调用）。主窗口本来 configuration.glass=false，不受影响；只影响
  Agent（glass）窗口 —— 恰是 patch-d0 需要对齐的对象。

幂等: [CD2-FORCE-NONGLASS]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-FORCE-NONGLASS]"
ANCHOR = "get isGlass(){return!!this.configuration.glass}"
INJECT = "get isGlass(){/*" + MARK + "*/return false}"

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d14] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d14] ERROR: isGlass getter anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d14] ERROR: anchor not unique ({src.count(ANCHOR)} occurrences)")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.pre-d14"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d14] isGlass forced to false (glass branches -> desktop logic)")
