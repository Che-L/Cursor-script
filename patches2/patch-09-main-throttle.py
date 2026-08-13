#!/usr/bin/env python3
"""
patch-09: Disable background throttling in the main process.

Chromium throttles renderer timers when the window is in the background, which
kills the remote bridge's 800ms /cmd polling (and other background work).
Cursor even dynamically re-enables throttling via
PowerMainService.setBackgroundThrottlingForOwner. We:

  1. set backgroundThrottling:false in the BrowserWindow webPreferences
  2. make setBackgroundThrottlingForOwner a no-op

Marker (idempotency): [CD-THROTTLE]
"""
import os
import shutil
import sys

MARK = "[CD-THROTTLE]"

# 1) webPreferences: add backgroundThrottling:false (appears 2x)
WP_OLD = "webPreferences:{...i,enableWebSQL:!1,spellcheck:!1"
WP_NEW = "webPreferences:{...i,backgroundThrottling:!1,/*" + MARK + "*/enableWebSQL:!1,spellcheck:!1"

# 2) dynamic throttle control no-op
TB_OLD = "setBackgroundThrottlingForOwner(e,t,r){const i=/^window:(\\d+)$/.exec(e);"
TB_NEW = "setBackgroundThrottlingForOwner(e,t,r){return;/*" + MARK + "*/const i=/^window:(\\d+)$/.exec(e);"


def patch_file(path, backup_dir=None):
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()

    if MARK in src:
        print(f"[patch-09] already applied (marker present), skipping {path}")
        return False

    if backup_dir:
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(backup_dir, "main.js.pre-patch-09"))
        print(f"[patch-09] backup -> {backup_dir}/main.js.pre-patch-09")

    n = 0
    if WP_OLD in src:
        src = src.replace(WP_OLD, WP_NEW)
        n += src.count(WP_NEW)  # count after replace: 1 per occurrence replaced
        n = src.count(MARK)  # simpler: count markers
    else:
        print("[patch-09] WARN: webPreferences anchor not found")

    if TB_OLD in src:
        src = src.replace(TB_OLD, TB_NEW, 1)
    else:
        print("[patch-09] WARN: setBackgroundThrottlingForOwner anchor not found")

    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"[patch-09] applied ({src.count(MARK)} marker(s)) to {path}")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: patch-09 <path-to-main.js> [backup-dir]")
        sys.exit(1)
    backup = sys.argv[2] if len(sys.argv) > 2 else None
    sys.exit(0 if patch_file(sys.argv[1], backup) else 2)
