#!/usr/bin/env python3
"""Direct2 patch-d1: run() 按模型路由闸门（v3，name/id 分离）。

direct/ 前缀的模型 -> 本地 agent 运行时（扩展直连上游，绕过 Cursor 服务器）；
其余模型 -> 官方云路径 this.client.run（需 Cursor 账号）。

可选重定向：独立开关 localStorage["cd-direct-redirect"]="1" 且当前模型非 direct/ 时，
把 requestedModel.modelId 替换成 direct 模型，使非 direct 选择被重定向到本地路径。

v2 修复（[CD2-REDIR-KNOWN]）：子代理（vision.md，model: inherit）经扩展 i5 解析后
模型以裸名（如 "MIMO 2.5"、无 direct/ 前缀）到达渲染进程 run()。旧版重定向把它
无条件改写成 defaultModel（textOnly）→ 子代理跑在纯文本模型上、看不到图。
v2：若当前模型命中配置 models 列表（是 direct2 自有模型），保留具体模型
（direct/ + 模型名）；仅对配置外的模型（Cursor 官方等）重定向到默认模型。

v3（2026-08 双供应商，name/id 分离）：known-model 判断改用 window.__cd2Cfg
（patch-d6 helper，旧格式自动迁移），按条目 **name**（兼容旧 id）匹配；
defaultModel 是模型条目 **name**（如 "DeepSeek V4 Flash"），重定向到
direct/<name>。子代理裸名（即 name）因此能正确命中并保留。

幂等: [CD2-GATE] + [CD2-REDIR-KNOWN] + [CD2-REDIR-NAME]
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-GATE]"
FIX_MARK = "[CD2-REDIR-KNOWN]"
NAME_MARK = "[CD2-REDIR-NAME]"

# v3：known 判断按 name（兼容 id），defaultModel 是模型 name
DEFM_FIX = (
    'var __known=false;'
    'var __c1b=null;try{__c1b=window.__cd2Cfg?window.__cd2Cfg():null}catch(__e1b){}'
    'if(__c1b&&Array.isArray(__c1b.models)){'
    'var __curm2=String(__curm).replace(/^direct\\//,"");'
    'for(var __rk=0;__rk<__c1b.models.length;__rk++){'
    'var __rm=__c1b.models[__rk];'
    'var __rn=String(__rm&&__rm.name||"");'
    'var __ri=String(__rm&&__rm.id||"");'
    'if(__rn===__curm2||__ri===__curm2){__known=true;break}}}'
    'var __defm=__known?__curm:String((__c1b&&__c1b.defaultModel)||"DeepSeek V4 Flash").replace(/^direct\\//,"");'
)

OLD = ('if(bl.localMode){try{h.onNetworkPhaseStart?.()}catch(m){'
       'this.logService.warn("[AgentClientService] onNetworkPhaseStart callback failed in local mode",m)}'
       'return this.runLocalAgentInExtensionHost(e,t,n,i,r,o,c,l,s,h)}'
       'return this.client.run(e,t,n,i,r,s,o,a,c,l,h)')
NEW = ('if((typeof window!=="undefined"&&window.__cdDirectEnabled?window.__cdDirectEnabled():true)'
       '&&(function(){try{'
       'var __rdo=false;try{__rdo=localStorage.getItem("cd-direct-redirect")==="1"}catch(__rde){}'
       'if(__rdo&&u&&u.requestedModel){'
       'var __curm=typeof u.requestedModel.modelId==="string"?u.requestedModel.modelId:"";'
       'if(__curm.indexOf("direct/")!==0){'
       + DEFM_FIX + '/*' + FIX_MARK + '*/' + '/*' + NAME_MARK + '*/'
       'var __nid="direct/"+__defm;'
       'u.requestedModel.modelId=__nid;'
       'if(u.requestedModel.name)u.requestedModel.name=__nid;'
       'try{console.log("[CD2] redirect "+__curm+" -> "+__nid)}catch(__rcl){}}'
       '}return true}catch(__re2){return true}})()'
       '&&(u&&u.requestedModel&&typeof u.requestedModel.modelId==="string"?u.requestedModel.modelId:"").indexOf("direct/")===0)'
       '{try{h.onNetworkPhaseStart?.()}catch(m){'
       'this.logService.warn("[AgentClientService] onNetworkPhaseStart callback failed in local mode",m)}'
       'return this.runLocalAgentInExtensionHost(e,t,n,i,r,o,c,l,s,h)}'
       '/*' + MARK + '*/return this.client.run(e,t,n,i,r,s,o,a,c,l,h)')

# 旧版升级锚点
OLD_DEFM = 'var __defm=String(__cfg1&&__cfg1.defaultModel||"deepseek-v4-flash").replace(/^direct\\//,"");'
# v2 的 DEFM_FIX 区域起点（已知模型判断）
V2_START = 'var __known=false;'

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

def backup():
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d1"))

if MARK in src:
    if NAME_MARK in src:
        print("[patch-d1] already applied (v3 with name-based redirect fix), skip")
        sys.exit(0)
    if FIX_MARK in src:
        # v2 -> v3：把旧的 DEFM_FIX 区域整体替换（自 `var __known=false;` 到 REDIR-KNOWN 标记）
        if src.count(V2_START) != 1:
            print(f"[patch-d1] ERROR: v2 defm start not unique ({src.count(V2_START)})")
            sys.exit(1)
        ps = src.find(V2_START)
        pe = src.find('/*' + FIX_MARK + '*/', ps)
        if pe < 0:
            print("[patch-d1] ERROR: v2 REDIR-KNOWN marker not found after defm start")
            sys.exit(1)
        backup()
        src = src[:ps] + DEFM_FIX + '/*' + FIX_MARK + '*/' + '/*' + NAME_MARK + '*/' + src[pe + len('/*' + FIX_MARK + '*/'):]
        open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
        print("[patch-d1] upgraded v2 -> v3 (name-based known-model check)")
        sys.exit(0)
    # v1 -> v3：替换 OLD_DEFM 行为新 DEFM_FIX（含已知模型判断）
    if src.count(OLD_DEFM) != 1:
        print(f"[patch-d1] ERROR: old defm line not unique ({src.count(OLD_DEFM)})")
        sys.exit(1)
    backup()
    src = src.replace(OLD_DEFM, DEFM_FIX + '/*' + FIX_MARK + '*/' + '/*' + NAME_MARK + '*/', 1)
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d1] upgraded v1 -> v3 (name-based known-model check)")
    sys.exit(0)

if OLD not in src:
    print("[patch-d1] ERROR: gate anchor not found")
    sys.exit(1)
backup()
src = src.replace(OLD, NEW, 1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d1] v3 gate applied (direct/* -> local, else -> cloud; name-based subagent preservation)")
