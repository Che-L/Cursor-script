#!/bin/bash
# Cursor Direct 2 macOS 构建脚本（幂等，可重复执行）
# 用法:
#   ./patch-direct2.sh                    # 默认打 Direct2 副本 ~/Applications/CursorDirect2.app
#   APP="/Applications/Cursor.app" ./patch-direct2.sh  # 打主安装（启动普通 Cursor 即 Direct2）
# 目标由环境变量 APP 指定，默认 ~/Applications/CursorDirect2.app（由原版 Cursor.app 拷贝而来）
set -euo pipefail

APP="${APP:-$HOME/Applications/CursorDirect2.app}"
RES="$APP/Contents/Resources"
OUT="$RES/app/out"
WORKBENCH="$OUT/vs/workbench/workbench.desktop.main.js"
LOADER="$OUT/vs/code/electron-sandbox/workbench/workbench.js"
MAIN="$OUT/main.js"
EXT_MAIN="$RES/app/extensions/cursor-agent-exec/dist/main.js"
BACKUP_DIR="$(dirname "$0")/backups/$(date +%Y%m%d%H%M%S)"

echo "==> Cursor Direct 2 patch"
echo "    App: $APP"
[ -d "$APP" ] || { echo "错误: 未找到 $APP" >&2; exit 1; }
mkdir -p "$BACKUP_DIR"
P2="$(cd "$(dirname "$0")" && pwd)/patches2"
SCR="$(cd "$(dirname "$0")" && pwd)/scripts"

# ---------------------------------------------------------------
# product.json — 禁用自动更新
# ---------------------------------------------------------------
P="$RES/app/product.json"
if grep -q '127.0.0.1:1/updates' "$P" 2>/dev/null; then
  echo "    [skip] product.json 已打过补丁"
else
  cp "$P" "$BACKUP_DIR/product.json"
  python3 - "$P" <<'EOF'
import json, sys
p = sys.argv[1]
d = json.load(open(p))
d['updateUrl'] = 'http://127.0.0.1:1/updates'
d['backupUpdateUrl'] = 'http://127.0.0.1:1/updates'
json.dump(d, open(p, 'w'), indent=1)
print('    [ok] product.json updateUrl -> 127.0.0.1:1')
EOF
fi

# ---------------------------------------------------------------
# workbench.desktop.main.js — 渲染进程补丁
# ---------------------------------------------------------------
# patch-d0：强制加载器用 desktop.main（新版本 glass.main 未打补丁，
# 若不绕过则下方全部渲染补丁失效）。必须先于其他渲染补丁。
# 若本机 Cursor 版本无 glass.desktop bundle 分流（旧版），锚点找不到，
# 下方 || 兜底打印 warn，不影响其余补丁。
echo "==> renderer loader patch (force desktop.main)"
python3 "$P2/patch-d0-force-desktop.py" "$LOADER" "$BACKUP_DIR" || echo "    [warn] patch-d0 exit=$?"
echo "==> workbench patches"
for f in patch-d6-ui.py patch-d1-gate.py patch-d2-creds.py patch-d4-sync-models.py patch-d4b-apm.py patch-d5c-prefix-strip.py patch-d7a-textonly-strip.py patch-13-context-window.py patch-d10-default-model.py patch-d11-toolcall-stagger.py patch-d12-thinking-group-open.py patch-d9d-hide-slowpool-banner.py patch-d14-force-nonglass.py patch-d15-unlock-model-picker.py; do
  echo "    [run] $f"
  python3 "$P2/$f" "$WORKBENCH" "$BACKUP_DIR" || echo "    [warn] $f exit=$?"
done

# ---------------------------------------------------------------
# out/main.js — safeStorage 明文 + 后台节流
# ---------------------------------------------------------------
echo "==> main.js patches"
python3 "$P2/patch-03-safe-storage.py" "$MAIN" "$BACKUP_DIR" || echo "    [warn] patch-03 exit=$?"
python3 "$P2/patch-09-main-throttle.py" "$MAIN" "$BACKUP_DIR" || echo "    [warn] patch-09 exit=$?"

# ---------------------------------------------------------------
# cursor-agent-exec 扩展 — direct/ 剥离 + thinking -> reasoning_effort
# ---------------------------------------------------------------
echo "==> extension patch"
python3 "$P2/patch-d5b-extension.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d5b exit=$?"
python3 "$P2/patch-d5e-extension-reason.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d5e exit=$?"
python3 "$P2/patch-d7b-extension-textonly.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7b exit=$?"
# patch-d9e：真实模型 id 写回 + 模型级 prompt 注入系统提示（v3 name/id 分离）。
# 锚点 /*[CD2-REASON]*/（d5e 产物），插入点在其后（d7b 之后）——若放 d7b 之前
# 会被 d7b 的区域自替换整体换掉。依赖 d5e/d7b 已注入，必须在其后。
python3 "$P2/patch-d9e-model-prompt.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d9e exit=$?"
python3 "$P2/patch-d7c-extension-enableimages.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7c exit=$?"
# patch-d7k：非 textOnly（视觉）模型下隐藏 vision 子代理——扩展侧 Task 工具
# 目录（Vj）里过滤 name=="vision" 的 customSubagent，模型看不到该类型就不会
# 主动调用（视觉模型自己就能看图）。依赖 d7c 的 enableImageFiles 锚点，必须在其后。
python3 "$P2/patch-d7k-vision-hide.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7k exit=$?"
python3 "$P2/patch-d7e-subagent-read.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7e exit=$?"
python3 "$P2/patch-d7g-subagent-vision-i5.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7g exit=$?"
python3 "$P2/patch-d7j-novisiontask.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7j exit=$?"
python3 "$P2/patch-d7i-builtin-agents.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d7i exit=$?"
python3 "$P2/patch-d5g-reasoning-content.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d5g exit=$?"
# patch-d11b：BYOK thinking 标题 markdown 解析（thinkingStyle 默认改传 CODEX，
# 与官方 Codex 模型同款观感；config 显式带风格时保留原值）。依赖 d5g 的 reasoning
# chunk 链路，必须在其后。
python3 "$P2/patch-d11b-thinking-style.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d11b exit=$?"
python3 "$P2/patch-d5h-schema-reasoning.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d5h exit=$?"
python3 "$P2/patch-d8-toolcall-stream.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d8 exit=$?"
# patch-d9b：工具结果图片 → 后续 user(image_url)。根因：direct/ 链路走
# openai-compatible serializer，其 case"tool" 丢弃 experimental_content（l9/i9
# 已把 Read 读图的 base64 保留在里面）→ vision 子代理只收到文本确认。方案 1：
# 只改 serializer，把 experimental_content 的 image parts 转成紧随的
# user(image_url) 消息（上游实测 tool(text)+user(image_url) 200 且模型能看图）。
python3 "$P2/patch-d9b-serializer-tool-image.py" "$EXT_MAIN" "$BACKUP_DIR" || echo "    [warn] patch-d9b exit=$?"
# ---------------------------------------------------------------
# 内置子代理分发：.cursor/agents/*.md 随构建复制进扩展 agents 目录
# （patch-d7i 已让该目录以最高优先级参与子代理扫描，用户无需手动添加）
# ---------------------------------------------------------------
BUILTIN_AGENTS="$RES/app/extensions/cursor-agent-exec/agents"
mkdir -p "$BUILTIN_AGENTS"
for f in "$(cd "$(dirname "$0")" && pwd)"/.cursor/agents/*.md; do
  if [ -f "$f" ]; then
    cp "$f" "$BUILTIN_AGENTS/" && echo "    [ok] builtin agent: $(basename "$f")"
  fi
done

# ---------------------------------------------------------------
# 语法检查（vm 全量解析；node --check 对 40MB 级 bundle 只校验前 ~14KB，
# 深层注入的错误检测不到，故不用）
# ---------------------------------------------------------------
echo "==> syntax check (vm full parse)"
node --experimental-vm-modules "$SCR/syntax-check.cjs" "$WORKBENCH" esm 2>/dev/null && echo "    [ok] workbench syntax"
node --experimental-vm-modules "$SCR/syntax-check.cjs" "$MAIN" esm 2>/dev/null && echo "    [ok] main.js syntax"
node "$SCR/syntax-check.cjs" "$EXT_MAIN" cjs && echo "    [ok] extension syntax"

# ---------------------------------------------------------------
# product.json checksums 重算（防 "installation appears to be corrupt"）
# ---------------------------------------------------------------
python3 - "$RES/app/product.json" "$RES/app" <<'EOF'
import json, hashlib, base64, os, sys
pj_path, app_root = sys.argv[1], sys.argv[2]
d = json.load(open(pj_path))
cks = d.get('checksums') or {}
changed = False
def resolve(app_root, rel):
    for base in (app_root, os.path.join(app_root, 'out')):
        fp = os.path.join(base, rel)
        if os.path.isfile(fp):
            return fp
    return None
for rel, old in cks.items():
    fp = resolve(app_root, rel)
    if not fp:
        print(f"    [warn] checksum 文件未找到: {rel}")
        continue
    h = base64.b64encode(hashlib.sha256(open(fp, 'rb').read()).digest()).decode().rstrip('=')
    if h != old:
        print(f"    [ok] checksum 更新: {rel}")
        cks[rel] = h
        changed = True
if changed:
    json.dump(d, open(pj_path, 'w'), indent=1)
    print("    [ok] product.json checksums 已写回")
else:
    print("    [skip] checksums 无需更新")
EOF

# ---------------------------------------------------------------
# 签名（Apple Silicon 要求至少 ad-hoc）
# ---------------------------------------------------------------
echo "==> 重新签名 (ad-hoc)"
codesign --force --deep --sign - "$APP" 2>/dev/null && echo "    [ok] ad-hoc 签名完成" || echo "    [warn] 签名失败（可用 run2.sh 直接启动二进制）"

echo "==> 完成"
