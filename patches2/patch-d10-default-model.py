#!/usr/bin/env python3
"""Direct2 patch-d10: 总开关打开时，Auto("default") 默认模型改为 direct/<defaultModel>。

需求：Cursor 每次打开默认落在内置 Auto 模型上；希望总开关（cd-direct-enabled=="1"）
打开时，chat surface 的默认/兜底/Auto 选择直接落到配置的 defaultModel（direct/ 前缀）。

两处注入（同一语义，两个链路）：

1. [CD2-DEFMOD] modelConfigService.getModelConfig(e)——**全局默认**：
   新建 composer、cmd-k、background-composer 等的默认模型唯一读取入口。在方法尾部
   （plan-execution 块之后、return 之前）注入：总开关开 && surface 为 chat 类 &&
   有效模型为 "default"/空 时，把 n.modelName 与 selectedModels 改写为
   direct/<defaultModel>。

2. [CD2-DEFMOD-S1I] 会话级归一化函数 S1i(e)——**恢复/旧会话**：
   每个 composer 会话在创建/恢复（getModelConfigForNewComposer 直接返回持久化的
   partialState.modelConfig，绕过 getModelConfig）、以及 setModelConfigForComposer
   更新时都经 S1i 归一化。恢复的旧会话持久化 modelName="default"，导致重启后该会话
   仍显示 Auto（用户实测现象）。在 S1i 开头注入同样改写：总开关开 && "default"/空 →
   direct/<defaultModel>。

v3（2026-08 双供应商，name/id 分离）：defaultModel 读取统一走 patch-d6 的
window.__cd2Cfg()（旧格式自动迁移），defaultModel 是模型条目 **name**（如
"DeepSeek V4 Flash"）→ 生成 direct/<name>，与 d4 注册的模型名一致。

- 只改"有效视图"不动存储：aiSettings.modelConfig 与会话持久化里仍存 "default"，
  总开关关闭后自动恢复 Auto 原样，零残留
- 显式点过 Auto（"default"）与从未选过（空）两种情况都覆盖；
  已选具体模型（direct/mimo 等）、多模型 ensemble 一律不碰
- plan-execution 不碰（它继承 composer maxMode、picker 有 use-chat-model 特殊逻辑）
- defaultModel 前缀处理沿用 patch-d1 模式（去 direct/ 再拼回，兼容用户写前缀）
- 幂等: [CD2-DEFMOD] / [CD2-DEFMOD-S1I]（区域自替换）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-DEFMOD]"
MARK_S1 = "[CD2-DEFMOD-S1I]"

# ---------- 注入 1：getModelConfig（全局默认） ----------
START1 = 'if(e==="plan-execution"){const i=this.getModelConfig("composer");n.maxMode=i.maxMode}'
INJECT1 = (
    'try{'
    'var __d10on=false;try{__d10on=localStorage.getItem("cd-direct-enabled")==="1"}catch(__d10e){}'
    'if(__d10on&&(e==="composer"||e==="cmd-k"||e==="background-composer"||e==="spec"||e==="deep-search"||e==="quick-agent")){'
    'var __d10cfg=null;try{__d10cfg=window.__cd2Cfg?window.__cd2Cfg():null}catch(__d10c){}'
    'var __d10defm=String(__d10cfg&&__d10cfg.defaultModel||"DeepSeek V4 Flash").replace(/^direct\\//,"");'
    'var __d10isD=(n.modelName==="default"||'
    '(n.selectedModels&&n.selectedModels.length===1&&n.selectedModels[0].modelId==="default")||'
    '((!n.modelName||n.modelName==="")&&(!n.selectedModels||!n.selectedModels.length)));'
    'if(__d10isD){n.modelName="direct/"+__d10defm;n.selectedModels=[{modelId:"direct/"+__d10defm,parameters:[]}]}'
    '}'
    '}catch(__d10x){}'
)

# ---------- 注入 2：S1i（会话级，恢复/旧会话） ----------
START2 = "function S1i(e){"
INJECT2 = (
    'try{'
    'var __s1on=false;try{__s1on=localStorage.getItem("cd-direct-enabled")==="1"}catch(__s1e){}'
    'if(__s1on){'
    'var __s1cfg=null;try{__s1cfg=window.__cd2Cfg?window.__cd2Cfg():null}catch(__s1c){}'
    'var __s1defm=String(__s1cfg&&__s1cfg.defaultModel||"DeepSeek V4 Flash").replace(/^direct\\//,"");'
    'var __s1isD=(e.modelName==="default"||'
    '(e.selectedModels&&e.selectedModels.length===1&&e.selectedModels[0].modelId==="default")||'
    '((!e.modelName||e.modelName==="")&&(!e.selectedModels||!e.selectedModels.length)));'
    'if(__s1isD){e={...e,modelName:"direct/"+__s1defm,selectedModels:[{modelId:"direct/"+__s1defm,parameters:[]}]}}'
    '}'
    '}catch(__s1x){}'
)


def patch_region(src, start, marker, fallback_end, inject, name):
    """替换 [start, end) 区域：end = marker（已打补丁）或 fallback_end（原生）第一个出现。"""
    if src.count(start) != 1:
        print(f"[patch-d10] ERROR: {name} start not unique ({src.count(start)})")
        sys.exit(1)
    ps = src.find(start)
    pe = src.find(marker, ps)
    if pe < 0:
        pe = src.find(fallback_end, ps)
        if pe < 0:
            print(f"[patch-d10] ERROR: {name} end not found after start")
            sys.exit(1)
    region = src[ps:pe]
    new_region = start + inject
    if region == new_region:
        return src, False
    return src[:ps] + new_region + src[pe:], True


src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

src, c1 = patch_region(src, START1, "/*" + MARK + "*/", "return n}", INJECT1, "inject1")
src, c2 = patch_region(src, START2, "/*" + MARK_S1 + "*/", "return{", INJECT2, "inject2")
changed = c1 or c2

if changed:
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d10"))
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d10] Auto(default) -> direct/<defaultModel> v3 (name-based) done")
else:
    print("[patch-d10] already up-to-date, skip")
