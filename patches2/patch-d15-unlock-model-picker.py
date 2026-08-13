#!/usr/bin/env python3
"""Direct2 patch-d15: 解锁模型选择器（免费/未登录用户的 locked 状态）。

背景（Windows 2026-08 构建 3.15.6 实测）：
  未登录（membership=FREE，直接连 opencode 直连，绕过 Cursor 账户）时，
  composer 的模型选择器被锁定：
    会员链: S()=g()&&!_()  (confirmed-free && 不在 treatment 组)
            -> vi()={isLocked:!0,...}
            -> eo() 有值 -> jo()=true -> 渲染 `ui-model-picker__trigger--locked`
  表现：点模型选择器弹不出列表，锁死 "Composer 2.5 Fast"，弹
  "Upgrade to unlock premium models"。direct/ 模型即使注册了也选不了。

本 patch：把 vi() 的 isLocked 分支条件恒置 false（S()&&!1），
  vi() 永远返回 undefined -> eo() undefined -> jo()=false ->
  渲染正常模型选择器（K6i）。所有模型（含 patch-d4 注入的 direct/ 系列）
  都可选择。S() 只在"免费用户锁定"相关分支使用，置 false 后：
  不强制锁定模型、不弹 upgrade、freeUserState 无值 —— 正是 fork 期望的
  无账户直连体验。

幂等: [CD2-UNLOCK-PICKER]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-UNLOCK-PICKER]"
ANCHOR = "const vi=pe(()=>{if(S())return{isLocked:!0,modelsDisabled:!1,onUpgradeClick:i}})"
INJECT = "const vi=pe(()=>{if(S()&&/*" + MARK + "*/!1)return{isLocked:!0,modelsDisabled:!1,onUpgradeClick:i}})"

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if MARK in src:
    print("[patch-d15] already applied, skip")
    sys.exit(0)
if ANCHOR not in src:
    print("[patch-d15] ERROR: vi isLocked anchor not found")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"[patch-d15] ERROR: anchor not unique ({src.count(ANCHOR)} occurrences)")
    sys.exit(1)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.pre-d15"))
src = src.replace(ANCHOR, INJECT, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d15] model picker unlocked (vi isLocked branch disabled)")
