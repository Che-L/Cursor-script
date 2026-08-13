#!/bin/bash
# 启动 Cursor Direct 2（独立 user-data-dir，与原版/ Direct1 完全隔离）
# 用法: ./run2.sh [--logging] [项目路径 ...]
# 无后台服务：直连由扩展/渲染进程内部完成。
set -e

APP="$HOME/Applications/CursorDirect2.app"
USER_DATA_DIR="$HOME/Library/Application Support/CursorDirect2"
BIN="$APP/Contents/MacOS/Cursor"

if [ ! -x "$BIN" ]; then
  echo "错误: 未找到 $BIN，请先运行 patch-direct2.sh" >&2
  exit 1
fi

mkdir -p "$USER_DATA_DIR"

ARGS=("--user-data-dir=$USER_DATA_DIR")
if [ "$1" = "--logging" ]; then
  ARGS+=("--enable-logging" "--log-file=$USER_DATA_DIR/cursor-direct2.log" "--v=1")
  shift
fi

echo "启动 Cursor Direct 2 (user-data: $USER_DATA_DIR) 附加参数: $*"
exec "$BIN" "${ARGS[@]}" "$@"
