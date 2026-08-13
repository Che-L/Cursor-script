#!/usr/bin/env python3
"""Direct2 patch-d4: 把配置里的模型注册为官方"正常模型"（direct/ 前缀）。

策略（比 v1 更稳）：不在 availableDefaultModels2 里写死，而是在
computeAvailableDefaultModels() 的【合并结果】t 上追加 direct 模型：

  1. 服务端目录同步会把完整内置目录写进 availableDefaultModels2（登录后），
     v1 那种"整块替换 availableDefaultModels2"会互相覆盖；
  2. 本 patch 在 computeAvailableDefaultModels 里从 localStorage 配置实时构造
     direct/* 模型并 t=t.concat(...)，与服务端目录天然并存、不打架，
     目录刷新后 direct 模型自动还在；
  3. window.__cdSyncModels 只负责 bump 目录 revision，让派生 store 重算
     （UI 保存配置后调用）；window.__cdMcs 挂服务引用。

模型 id 统一加 "direct/" 前缀；contextWindow -> window.__cdContextWindows
（patch-13 上下文显示依赖）。幂等: [CD2-MODELS]

v5（2026-08）：档位支持 **off/none（Off）+ enable/on（Enable）** 开关语义，
大小写不敏感，适配只支持"开/关"思考的旧模型：
  - off/none → 上游 reasoning_effort="none"（关思考）
  - enable/on → 上游 reasoning_effort = defaultReasoning（真实档位）否则 "medium"（开思考）
  - 同 effort 的档位去重（如 ["none","off"] 只留一项）；默认档位优先级：
    defaultReasoning → enable/on → medium → 第一个

v4（2026-08 双供应商，name/id 分离）：模型以 **name（显示名，唯一）** 注册
（`direct/<name>`），clientDisplayName/inputboxShortModelName = name（选择器
显示友好名）；**id 是真实上游模型号**（请求时由 d5c 解析、扩展写回 e.model）。
支持同一 id 多条不同配置（不同 name/provider/prompt/档位）。配置读取统一走
patch-d6 的 window.__cd2Cfg（旧格式自动迁移）。思考档位 variants 同 v3。

思考档位（patch-d4 v2，2026-08）：
  - 每个模型显示的档位完全由配置文件驱动：模型条目 thinkingLevels
    （未声明 → 该模型无 Thinking 档位，parameterDefinitions 为空）
  - 档位值域（映射到上游 reasoning_effort）：
      none/minimal/low/medium/high/xhigh/max
  - 档位数组为空（[]）→ 该模型不生成 Thinking 参数定义（UI 不显示下拉）
  - 模型注册闸门：独立开关 localStorage["cd-direct-enabled"]=="1"
    （总开关不在配置 JSON 里，关闭后不注册 direct 模型）
  - 上下文兜底表改为 OpenCode Go（zen/go/v1）models.dev 真实值；
    配置里每模型 contextWindow 优先。
"""
import os, shutil, sys

PATH = sys.argv[1]
BACKUP = sys.argv[2] if len(sys.argv) > 2 else None

MARK = "[CD2-MODELS]"
ANCHOR = 'localProviderModelIds??[];return pxu(t,n,bl.localMode)'
# 已打补丁 bundle 的区域起点（MARK 紧跟锚点头部）
START = 'localProviderModelIds??[];/*' + MARK + '*/'
TAIL = 'return pxu(__dm4&&__dm4.length?t.concat(__dm4):t,n,bl.localMode)'

# 每模型默认上下文（配置 JSON 未指定 contextWindow 时兜底）。
# 只保留默认配置里的两个模型（MIMO + DeepSeek）；配置里新加的模型未声明
# contextWindow 时统一兜底 200000。key 用真实模型 id。
CTX = ('{"deepseek-v4-flash":272000,"mimo-v2.5":272000}')

# 档位值 -> [reasoning_effort 值, UI displayName]
LV_MAP = ('{"none":["none","Off"],"minimal":["minimal","Minimal"],"low":["low","Low"],'
          '"medium":["medium","Medium"],"high":["high","High"],"xhigh":["xhigh","Extra High"],'
          '"max":["max","Max"]}')

BODY = (
    'try{'
    'window.__cdMcs=window.__cdMcs||this;'
    'if(!window.__cdSyncModels){window.__cdSyncModels=function(){try{'
    'var __rs9=window.__cdMcs&&window.__cdMcs.reactiveStorageService;'
    'if(__rs9&&__rs9.bumpAvailableModelsCatalogRevision)__rs9.bumpAvailableModelsCatalogRevision()'
    '}catch(__e9){}}}'
    'var __cd2n=null;try{__cd2n=window.__cd2Cfg?window.__cd2Cfg():null}catch(__e5){}'
    'window.__cdContextWindows={};'
    'var __lvMap=' + LV_MAP + ';'
    'if(__cd2n&&__cd2n.models&&__cd2n.models.length&&'
    '(function(){try{return localStorage.getItem("cd-direct-enabled")==="1"}catch(__ce4){return false}})()){'
    'var __ctx4=' + CTX + ';'
    'var __dm4=[],__cw4={};'
    'for(var __j4=0;__j4<__cd2n.models.length;__j4++){'
    'var __md4=__cd2n.models[__j4];'
    'var __rid4=(__md4&&__md4.name)||"";'
    'if(!__rid4)continue;'
    'var __real4=(__md4&&__md4.id)||__rid4;'
    'var __nm4="direct/"+__rid4;'
    'var __cwx4=(__md4&&__md4.contextWindow&&__md4.contextWindow>0)?__md4.contextWindow:(__ctx4[__real4]||2e5);'
    '__cw4[__nm4]=__cwx4;'
    'var __mlv4=(__md4&&Array.isArray(__md4.thinkingLevels))?__md4.thinkingLevels:[];'
    'var __lv5l=[];'
    'for(var __z5=0;__z5<__mlv4.length;__z5++)__lv5l.push(String(__mlv4[__z5]).toLowerCase());'
    'var __dft4="",__defE4="medium";'
    'if(__md4&&__md4.defaultReasoning){__dft4=String(__md4.defaultReasoning).toLowerCase();__defE4=__dft4;}'
    'else if(__lv5l.indexOf("enable")>=0||__lv5l.indexOf("on")>=0){__dft4="enable";}'
    'else if(__lv5l.indexOf("medium")>=0){__dft4="medium";}'
    'else if(__lv5l.length){__dft4=__lv5l[0];}'
    'if(__defE4==="enable"||__defE4==="on"||__defE4==="off"||__defE4==="none")__defE4="medium";'
    'var __dftEff4="medium";'
    'if(__dft4==="off"||__dft4==="none")__dftEff4="none";'
    'else if(__dft4==="enable"||__dft4==="on")__dftEff4=__defE4;'
    'else __dftEff4=__dft4;'
    'var __ev4=[],__vi4=0;'
    'for(;__vi4<__mlv4.length;__vi4++){'
    'var __lv4=String(__mlv4[__vi4]).toLowerCase();'
    'var __val4="",__lab4="";'
    'if(__lv4==="off"||__lv4==="none"){__val4="none";__lab4="Off";}'
    'else if(__lv4==="enable"||__lv4==="on"){__val4=__defE4;__lab4="Enable";}'
    'else{var __mm4=__lvMap[__lv4];if(__mm4){__val4=__mm4[0];__lab4=__mm4[1];}}'
    'var __dup4=false;for(var __d4=0;__d4<__ev4.length;__d4++){if(__ev4[__d4].value===__val4){__dup4=true;break}}'
    'if(__val4&&!__dup4)__ev4.push({value:__val4,displayName:__lab4});'
    '}'
    'var __pds4=[];'
    'if(__ev4.length)__pds4.push({id:"reasoning",label:"Thinking",markdownTooltip:"Reasoning effort (direct/ models)",parameterType:{enumParameter:{values:__ev4}}});'
    'var __variants4=[];'
    'if(__ev4.length){for(var __w4=0;__w4<__ev4.length;__w4++){'
    '__variants4.push({name:__nm4+"@"+__ev4[__w4].value,displayName:__rid4,'
    'parameterValues:[{id:"reasoning",value:__ev4[__w4].value}],'
    'isMaxMode:false,isDefaultNonMaxConfig:__ev4[__w4].value===__dftEff4,isDefaultMaxConfig:false});}}'
    '__dm4.push({name:__nm4,clientDisplayName:__rid4,inputboxShortModelName:__rid4,'
    'contextWindow:__cwx4,defaultOn:true,supportsAgent:true,supportsMaxMode:true,supportsNonMaxMode:true,'
    'supportsThinking:__pds4.length>0,supportsImages:false,isRecommendedForBackgroundComposer:false,'
    'parameterDefinitions:__pds4,'
    'variants:__variants4,idAliases:[],modelPickerBadges:[],category:"direct",isLocalProvider:true,'
    'namedModelSectionIndex:0,id:__nm4});'
    '}'
    'window.__cdContextWindows=__cw4;'
    'try{console.log("[CD2] direct models="+__dm4.length)}catch(__e6){}'
    '}'
    '}catch(__e7){}'
)

INJECT = '/*' + MARK + '*/' + BODY

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
applied = False

if START in src:
    # 已打过旧版 → 区域自替换升级
    if src.count(START) != 1:
        print(f"[patch-d4] ERROR: start marker not unique ({src.count(START)})")
        sys.exit(1)
    ps, pe = src.find(START), src.find(TAIL)
    if pe < 0:
        print("[patch-d4] ERROR: tail not found after marker")
        sys.exit(1)
    region = src[ps:pe]
    new_region = 'localProviderModelIds??[];' + INJECT
    if region == new_region:
        print("[patch-d4] already up-to-date, skip")
        sys.exit(0)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d4"))
    src = src[:ps] + new_region + src[pe:]
    applied = True
    print("[patch-d4] injection replaced v4 (name-based registration)")
else:
    if src.count(ANCHOR) != 1:
        print(f"[patch-d4] ERROR: stock anchor not found/unique ({src.count(ANCHOR)})")
        sys.exit(1)
    if BACKUP:
        os.makedirs(BACKUP, exist_ok=True)
        shutil.copy2(PATH, os.path.join(BACKUP, "workbench.desktop.main.js.pre-d4"))
    src = src.replace(ANCHOR, 'localProviderModelIds??[];' + INJECT + TAIL, 1)
    applied = True
    print("[patch-d4] direct/* models appended v4 (name-based registration)")

if applied:
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("[patch-d4] done")
