#!/bin/bash
# Direct2 调查工作流：把压缩 bundle 美化后用于阅读/调查（不参与构建，不改原文件）
# 用法: ./scripts/beautify.sh [extension|workbench|main|all]   (默认 all)
set -euo pipefail

APP="$HOME/Applications/CursorDirect2.app/Contents/Resources/app"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$REPO/debug"
mkdir -p "$OUT"

job() {
  local name="$1" src="$2"
  if [ ! -f "$src" ]; then echo "    [skip] $name: 文件不存在 $src"; return; fi
  echo "==> $name"
  # workbench 太大，prettier 默认 4GB 堆会 OOM；显式给 8GB
  NODE_OPTIONS="--max-old-space-size=8192" /usr/bin/time -p prettier "$src" > "$OUT/$name.pretty.js" 2> "$OUT/$name.time"
  echo "    -> $OUT/$name.pretty.js ($(wc -c < "$OUT/$name.pretty.js") bytes)"
  cat "$OUT/$name.time" | grep -E "real|user" || true
}

target="${1:-all}"
case "$target" in
  extension) job extension-main "$APP/extensions/cursor-agent-exec/dist/main.js" ;;
  workbench) job workbench "$APP/out/vs/workbench/workbench.desktop.main.js" ;;
  main)      job electron-main "$APP/out/main.js" ;;
  all)
    job extension-main "$APP/extensions/cursor-agent-exec/dist/main.js"
    job workbench "$APP/out/vs/workbench/workbench.desktop.main.js"
    job electron-main "$APP/out/main.js"
    ;;
esac
echo "done."
