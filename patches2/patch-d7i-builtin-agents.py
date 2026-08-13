#!/usr/bin/env python3
"""Direct2 patch-d7i: 内置子代理目录（最高优先级）—— 随 app 分发的自定义子代理。

Cursor 自定义子代理来源（扩展 bundle 组装处）：
  $e = 每个 workspace 一个 ln 实例（<workspace>/.cursor/agents[/.claude/agents]）
  Ve = 用户主目录 ln 实例（~/.cursor/agents[/.claude/agents]）
  ze = 插件 agents
  Ke = k.o_([...$e, Ve, ze])  合并器按 name 去重、先到先得

本 patch 在 ln.computeAgentsDirs()（唯一，@4197033）里把内置目录
  <扩展根>/agents（__dirname 的上一级，即 .../cursor-agent-exec/agents）
unshift 到每个实例的扫描数组最前。合并器"先到先得" → 最终优先级：
  内置（我们） > 项目 .cursor/agents > 用户 ~/.cursor/agents > 插件

内置文件由 patch-direct2.sh 构建时从 .cursor/agents/*.md 复制进扩展 agents 目录，
用户无需手动添加任何文件；若用户想覆盖，改内置文件本身（或换名字）。

第二段注入（[CD2-BUILTIN-CONT]）：load() 里 kt 扫描器带 containmentRootDir
（workspace 实路径），内置目录在 app 包内、workspace 之外会被直接跳过，
导致 vision.md 永远加载不出来。对 source==="builtin" 的目录跳过 containment
（内置目录受 app 包保护，无需 workspace 约束）。

幂等: [CD2-BUILTIN-AGENTS] + [CD2-BUILTIN-CONT]（区域自替换）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

def backup():
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.agent-exec.pre-d7i"))

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

# ---------------------------------------------------------------
# 段 1：computeAgentsDirs() unshift 内置目录
# ---------------------------------------------------------------
MARK = "[CD2-BUILTIN-AGENTS]"
START = "/*" + MARK + "*/"
ANCHOR = 't=[{dirPath:(0,o.join)(e,".cursor","agents"),source:this.cursorAgentsSource}];'
UNSHIFT = 't.unshift({dirPath:(0,o.join)(__dirname,"..","agents"),source:"builtin"});'
INJECT = START + UNSHIFT

if START in src:
    ps = src.find(START)
    if src[ps:ps + len(INJECT)] == INJECT:
        print("[patch-d7i] builtin dir injection up-to-date, skip")
    else:
        # 自修复：替换旧注入（marker → 该语句结束的 ';'）
        pe = src.find(';', ps + len(START))
        if pe < 0:
            print("[patch-d7i] ERROR: unshift statement end not found")
            sys.exit(1)
        backup()
        src = src[:ps] + INJECT + src[pe + 1:]
        print("[patch-d7i] injection repaired")
else:
    if src.count(ANCHOR) != 1:
        print(f"[patch-d7i] ERROR: anchor not unique ({src.count(ANCHOR)})")
        sys.exit(1)
    backup()
    src = src.replace(ANCHOR, ANCHOR + INJECT, 1)
    print("[patch-d7i] builtin agents dir prepended (highest priority)")

# ---------------------------------------------------------------
# 段 2：load() 对 builtin 源跳过 containment（kt 会拒掉 workspace 外目录）
# ---------------------------------------------------------------
CMARK = "[CD2-BUILTIN-CONT]"
CSTART = "/*" + CMARK + "*/"
CANCHOR = 'const e=await an(n,this.allowExternalAgentSymlinks?void 0:this.workspacePath);'
CINJECT = CSTART + 'const e=await an(n,"builtin"===s?void 0:this.allowExternalAgentSymlinks?void 0:this.workspacePath);'

if CSTART in src:
    ps = src.find(CSTART)
    if src[ps:ps + len(CINJECT)] == CINJECT:
        print("[patch-d7i] builtin containment up-to-date, skip")
    else:
        pe = src.find(';', ps + len(CSTART))
        if pe < 0:
            print("[patch-d7i] ERROR: builtin containment statement end not found")
            sys.exit(1)
        backup()
        src = src[:ps] + CINJECT + src[pe + 1:]
        print("[patch-d7i] builtin containment injection repaired")
else:
    if src.count(CANCHOR) != 1:
        print(f"[patch-d7i] ERROR: load() anchor not unique ({src.count(CANCHOR)})")
        sys.exit(1)
    backup()
    src = src.replace(CANCHOR, CINJECT, 1)
    print("[patch-d7i] builtin source bypasses workspace containment")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
