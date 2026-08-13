#!/usr/bin/env python3
"""Direct2 patch-d2: getLocalAgentProviderConfig 直连上游（v3，双供应商）。

渲染进程解析本地 agent 的供应商配置时，直接返回用户配置的
endpoint/apiKey（不再指向本机 relay）。v3 解析 provider（patch-d5c 的
__cd_provider 参数 / __cd2Cur 条目）：
  - provider.key 形如 "keyN" → localStorage["cd-direct-api-key-N"]
    （N 任意正整数；面板默认提供 key1~key5）
  - 兜底旧格式：顶层 endpoint + key1；key1 兼容旧 cd-direct-api-key
不再内置默认 key：用户必须在 Settings > Models 页填写 API Key，
否则 apiKey 为空、请求会 401。

依赖：patch-d6（__cd2ProviderById）。幂等: [CD2-CREDS]（区域自替换）
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-CREDS]"
DEFAULT_EP = "https://opencode.ai/zen/go/v1"
START = "async getLocalAgentProviderConfig(e,t){"
END = 'const n="[AgentClientService][getLocalAgentProviderConfig]"'

INJECT = (
    "try{"
    "window.__cd2Cur=window.__cd2Cur||null;"
    'var __prov=null;'
    'var __ent=window.__cd2Cur||null;'
    'if(__ent){try{__prov=window.__cd2ProviderById?window.__cd2ProviderById(__ent.provider):null}catch(__d1){}'
    'if(!__prov){try{var __p1p=window.__cd2Cfg?window.__cd2Cfg():null;'
    'if(__p1p&&__p1p.providers&&__p1p.providers[0])__prov=__p1p.providers[0]}catch(__d2){}}}'
    'if(!__prov){'
    'try{if(t&&t.requestedModel&&t.requestedModel.parameters&&Array.isArray(t.requestedModel.parameters)){'
    'for(var __di=0;__di<t.requestedModel.parameters.length;__di++){'
    'if(t.requestedModel.parameters[__di]&&t.requestedModel.parameters[__di].id==="__cd_provider"){'
    'try{__prov=window.__cd2ProviderById?window.__cd2ProviderById(String(t.requestedModel.parameters[__di].value||"")):null}catch(__d3){}'
    'break}}}}catch(__d4){}}'
    'if(!__prov){'
    'var __c2=null;try{__c2=JSON.parse(localStorage.getItem("cd-direct-config")||"null")}catch(__d5){}'
    '__prov={endpoint:(__c2&&__c2.endpoint)||"' + DEFAULT_EP + '",key:"key1"};'
    '}'
    'var __endpoint=__prov&&__prov.endpoint?__prov.endpoint:"' + DEFAULT_EP + '";'
    'var __slot=1;'
    'if(__prov&&__prov.key){'
    'var __km=/^key([1-9][0-9]*)$/.exec(String(__prov.key));'
    'if(__km){__slot=parseInt(__km[1],10)}'
    '}'
    'var __key="";'
    'try{'
    '__key=localStorage.getItem("cd-direct-api-key-"+__slot)||"";'
    'if(__slot===1&&!__key){__key=localStorage.getItem("cd-direct-api-key")||""}'
    'if(!__key&&__slot===1){'
    'var __c3=null;try{__c3=JSON.parse(localStorage.getItem("cd-direct-config")||"null")}catch(__d6){}'
    '__key=(__c3&&__c3.apiKey)||""}'
    '}catch(__d7){}'
    'return{baseUrl:__endpoint,apiKey:__key,customHeaders:{}}'
    "}catch(_){}"
    "/*" + MARK + "*/"
)

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if src.count(START) != 1:
    print(f"[patch-d2] ERROR: head {START} not found/unique ({src.count(START)})")
    sys.exit(1)
if src.count(END) != 1:
    print(f"[patch-d2] ERROR: end anchor {END} not found/unique ({src.count(END)})")
    sys.exit(1)
ps, pe = src.find(START), src.find(END)
region = src[ps:pe]
new_region = START + INJECT
if region == new_region:
    print("[patch-d2] already up-to-date, skip")
    sys.exit(0)
if BACKUP:
    os.makedirs(BACKUP, exist_ok=True)
    shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d2"))
src = src[:ps] + new_region + src[pe:]
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("[patch-d2] credentials -> provider-based (endpoint + key1/key2) v3")
