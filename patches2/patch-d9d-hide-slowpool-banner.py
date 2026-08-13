#!/usr/bin/env python3
"""Direct2 patch-d9d: 隐藏 Cursor slow pool 引流 banner（"Get faster responses"）。

背景：Cursor 新用量政策——账号额度耗尽后服务端返回 isInSlowPool:true，
composer 顶部常驻显示 "Get faster responses" banner（升级引流，无关闭按钮，
官方员工 2026-06-01 论坛确认是"用量限制指示器"而非广告）。对 direct/ 直连
（BYOK 等价物）用户零实际影响（官方确认 BYOK 无 slow pool），纯噪音。

方案（视觉层，零逻辑改动）：banner 根元素由模板工厂创建：
  RZf=Fe("<div class=usage-limit-policy-banner><div class=usage-limit-policy-banner-content>")
在根 div 上加内联 style=display:none 直接隐藏。不触碰任何状态机/服务，
HARD_BLOCK（真阻断）、AUTO_SWITCH、credit grant 等提示在不同组件渲染，不受影响。

幂等: [CD2-HIDESLOWPOOL] 内联 style 已存在则跳过。
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

OLD = 'RZf=Fe("<div class=usage-limit-policy-banner><div class=usage-limit-policy-banner-content>")'
NEW = 'RZf=Fe("<div class=usage-limit-policy-banner style=display:none><div class=usage-limit-policy-banner-content>")'

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

if 'usage-limit-policy-banner style=display:none' in src:
    print("[patch-d9d] banner hide already applied, skip")
    sys.exit(0)

if src.count(OLD) != 1:
    print(f"[patch-d9d] ERROR: anchor not unique ({src.count(OLD)})")
    sys.exit(1)

if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d9d"))

src = src.replace(OLD, NEW, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d9d] done (slow pool banner hidden via display:none)")
