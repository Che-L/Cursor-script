# Cursor Direct 2 — 开发/实现记录

> 本文件是项目的**实现细节**文档：架构、补丁原理、实现链路、修复记录、调试经验、TODO。
> 面向**改造/排查**场景；项目介绍与日常使用看 [README](../README.md)。

---

## 目录

- [架构总览](#架构总览)
- [补丁清单](#补丁清单)
- [Windows 特有坑：glass bundle](#windows-特有坑glass-bundle)
- [图片处理实现链路（textOnly / vision 子代理）](#图片处理实现链路textonly--vision-子代理)
- [多档位 thinking 实现链路](#多档位-thinking-实现链路)
- [修复记录](#修复记录)
- [已验证（CDP 9223 实测）](#已验证cdp-9223-实测)
- [关键调试经验](#关键调试经验)
- [已知问题（不打算解决）](#已知问题不打算解决)
- [TODO（按序解决）](#todo按序解决)

---

## 架构总览

无 relay、无后台服务、无配置文件。全部逻辑通过**打补丁**注入 Cursor 的
渲染进程 bundle（`workbench.desktop.main.js`）、主进程 bundle（`main.js`）与
`cursor-agent-exec` 扩展 bundle；配置/开关存在 `localStorage`（`cd-direct-*`）。

```
composer 选模型
  → 默认模型解析 [patch-d10]：modelConfigService.getModelConfig() 尾部——总开关
      开时把「Auto("default")/未选过」改写为 direct/<defaultModel>（不碰已选
      具体模型/ensemble/plan-execution；只改返回值不动存储，关开关零残留）
  → AgentClientService.run() 闸门 [patch-d1]
      重定向（可选）：cd-direct-redirect=1 且模型非 direct/ → 改成 direct/<defaultModel>
      direct/*  → runLocalAgentInExtensionHost → cursor-agent-exec 扩展
      else      → this.client.run（官方云）
  → 入口 [patch-d5c]：剥 direct/ 前缀 → 按 name 查模型条目（window.__cd2EntryFor）
      + 注入 __cd_direct / reasoning / __cd_provider / __cd_model_id / __cd_prompt
      参数（真实模型 id 与 prompt 随参数下发，条目暂存 window.__cd2Cur）
  → 标记 [patch-d7a]：textOnly 模型 → 注入 __cd_text_only / __cd_vision_model
    参数标记（非 textOnly 完全不动）
  → getLocalAgentProviderConfig [patch-d2]：按 provider 取 endpoint + key1/key2
    密钥（__cd2ProviderById）
  → 扩展 Ume fetch 改写器 [patch-d5e]：direct 模型 reasoning 档位 → reasoning_effort
  → 扩展模型 id/prompt [patch-d9e]：e.model 写回真实模型 id + 模型 prompt 追加到
    system 消息末尾（会话记忆 __cdModelInfo 按 name 续注入工具轮重建请求）
  → 原生路径块 [patch-d7c]：textOnly 模型 → enableImageFiles:true（用户消息带
    <image_files> 路径文本块，不丢路径）
  → 扩展剥图 [patch-d7b]：带 __cd_text_only 标记或命中会话记忆 → 过滤图片部件/
    纯图补占位/工具结果 JSON 内嵌图丢弃 + 记录 <image_files> 路径入会话记忆
    （工具轮无标记请求按模型 name 记忆同样剥）
  → 子代理看图 [patch-d7i + d7g]：内置 vision 子代理随构建自动分发（最高优先级），
     i5 仅对 `vision` 子代理 → 模型覆盖为 defaultVisionModel（name）+ <image_files>
     路径块注入子代理 prompt（explore/general 等原生子代理一律不碰）
  → 上游（直连，经 Node undici，Authorization 大小写无碍）
```

**模型注册（patch-d4）**：在 `computeAvailableDefaultModels()` 合并结果上**追加**
direct 模型（不写存储），与服务端目录（内置模型）天然并存、目录刷新后仍在；
每个模型以 **name（显示名，`direct/<name>`）** 注册、选择器显示 name、id 是真实
上游模型号；Thinking 档位按配置的模型 `thinkingLevels` 动态生成
`parameterDefinitions`（未声明 → 空参数定义 + `supportsThinking=false`，不显示
Thinking 选项）。direct 模型按 `thinkingLevels` 构造 variants（每档一个，默认档位标
`isDefaultNonMaxConfig`），使 picker 的默认勾选/点击逻辑与原生模型一致。

**其余支撑补丁**：上下文显示 [patch-13]、Settings UI [patch-d6]、safeStorage/节流
[patch-03/09]、Windows 桌面 bundle 强制 [patch-d0/d14]、模型选择器解锁
[patch-d15]、slow pool banner 隐藏 [patch-d9d]。

---

## 补丁清单

| 补丁 | 打在哪 | 作用 |
|------|--------|------|
| `patch-d0-force-desktop.py` | workbench | Windows：强制加载器用 desktop bundle（绕过 glass bundle，见下文） |
| `patch-d1-gate.py` | workbench | `AgentClientService.run()` 闸门：direct/* → 本地扩展，否则官方云；可选重定向（v2 `[CD2-REDIR-KNOWN]` 对配置内模型保留具体模型） |
| `patch-d2-creds.py` | workbench | `getLocalAgentProviderConfig` 按 provider 取 endpoint + API Key |
| `patch-d4-sync-models.py` | workbench | 把 direct 模型追加进 `computeAvailableDefaultModels()`（v3：按 `thinkingLevels` 构造 variants） |
| `patch-d4b-apm.py` | workbench | ModelPicker `APm`：variants 空时透传用户选的档位参数 |
| `patch-d5b-extension.py` | 扩展 | 请求体改写器注入（早期版本，现主要职责并入 d5e） |
| `patch-d5c-prefix-strip.py` | workbench | `runLocalAgentInExtensionHost` 入口剥 `direct/` 前缀 + 注入 `__cd_direct`/`reasoning`/provider/id/prompt 参数 |
| `patch-d5e-extension-reason.py` | 扩展 | Ume fetch 改写器开头：`reasoning` 档位 → 请求体 `reasoning_effort` |
| `patch-d5g-reasoning-content.py` | 扩展 | chat doStream：`delta.reasoning_content` → AI SDK `reasoning` chunk |
| `patch-d5h-schema-reasoning.py` | 扩展 | zod schema 的 delta 保留 `reasoning_content` 字段 |
| `patch-d6-ui.py` | workbench | Settings > Models 页 UI（开关 + JSON 输入框 + 5 个 Key 槽位） |
| `patch-d7a-textonly-strip.py` | workbench | textOnly 模型注入 `__cd_text_only`/`__cd_vision_model` 标记 |
| `patch-d7b-extension-textonly.py` | 扩展 | 剥图片部件/纯图补占位/工具 JSON 内嵌图丢弃 + 会话记忆 |
| `patch-d7c-extension-enableimages.py` | 扩展 | textOnly 模型 → `enableImageFiles:true`（生成 `<image_files>` 路径块） |
| `patch-d7e-subagent-read.py` | 扩展 | 子代理读图（早期方案，已并入 d7g/d9b） |
| `patch-d7g-subagent-vision-i5.py` | 扩展 | i5 仅对 `vision` 子代理：模型覆盖为 `defaultVisionModel` + 路径块注入 prompt |
| `patch-d7i-builtin-agents.py` | 扩展 | `computeAgentsDirs()` 把内置 `agents/` 目录置顶（vision 子代理全局自动分发） |
| `patch-d7j-novisiontask.py` | 扩展 | vision 子代理禁止再派生子代理（防环，与 d7g 双重） |
| `patch-d7k-vision-hide.py` | 扩展 | 视觉模型（非 textOnly）作主 Agent 时从 Task 工具隐藏 vision 子代理 |
| `patch-d8-toolcall-stream.py` | workbench | tool-call 流式事件（早期建卡方案，后续由 d11 错峰取代） |
| `patch-d9b-serializer-tool-image.py` | 扩展 | serializer `case"tool"`：从 `experimental_content`/`content` 取工具结果图片 → `user(image_url)` |
| `patch-d9c-debug-log.py` | 扩展 | 调试日志（`process.getBuiltinModule("fs")` 写 `cd2-*.log`） |
| `patch-d9d-hide-slowpool-banner.py` | workbench | 隐藏 "Get faster responses" slow pool 引流 banner |
| `patch-d9e-model-prompt.py` | 扩展 | 请求体写回真实模型 id + 模型 prompt 追加到 system 消息末尾 |
| `patch-d10-default-model.py` | workbench | `getModelConfig()` 尾部：总开关开时 Auto/未选过 → `direct/<defaultModel>` |
| `patch-d11-toolcall-stagger.py` | workbench | 工具卡片 1s 错峰揭示（并行 tool_calls 不再同时蹦） |
| `patch-d11b-thinking-style.py` | 扩展 | thinking 标题统一按 CODEX 风格解析 markdown 头 |
| `patch-d12-thinking-group-open.py` | workbench | thinking 组流式时自动展开（`isStreaming` 信号） |
| `patch-d14-force-nonglass.py` | workbench | Windows：恒置 `isGlass=false`（glass 命令路由在 desktop bundle 不存在） |
| `patch-d15-unlock-model-picker.py` | workbench | Windows：解锁免费/未登录用户的模型选择器（否则弹 "Upgrade to unlock premium models"） |
| `patch-03-safe-storage.py` | 主进程 | safeStorage 相关适配 |
| `patch-09-main-throttle.py` | 主进程 | 请求节流 |
| `patch-13-context-window.py` | workbench | 上下文窗口显示（`__cdContextWindows`） |

---

## Windows 特有坑：glass bundle

**现象**：补丁全部应用、三个 bundle 语法检查通过，但运行后所有注入全局
（`__cdSyncModels` / `__cdMcs` / `__cdDirectEnabled`）undefined，且无任何异常、
工作台正常挂载（极具迷惑性）。

**根因**：Cursor 3.15.6（2026-08 构建）同时打包 `workbench.desktop.main.js` 与
`workbench.glass.main.js` 两个渲染 bundle；electron-sandbox 的
`out/vs/code/electron-sandbox/workbench/workbench.js` 入口按窗口配置 `glass===true`
决定加载哪个：

```js
v.load("vs/workbench/workbench.desktop.main",{
  resolveEsModule:function(i){return i.glass===!0?
    "vs/workbench/workbench.glass.main":"vs/workbench/workbench.desktop.main"}})
```

窗口配置 `glass=true` 时加载的是**未补丁的 glass bundle** → 渲染补丁全部失效。
补丁打在 `workbench.desktop.main.js` 上，而它从不执行。

**修复（`patch-d0-force-desktop.py`）**：把 `resolveEsModule` 强制返回
`workbench.desktop.main`（已补丁 bundle），使 fork 的渲染补丁全部生效。
glass 只在 bundle 选择时被绕过，其余 glass 分支（启动 splash 样式等）保持原样。

**排查手法**：控制台报错栈会露出真实 bundle 路径（`.../workbench.glass.main.js`）；
`grep` 补丁标记（如 `__cdSyncModels`）区分哪个 bundle 被打了补丁；CDP
`performance.getEntriesByType('resource')` 或 `document.scripts` 确认加载入口。

**注意**：`patch-direct2-win.sh` 的 workbench 段**必须**先跑 `patch-d0` 再跑其他渲染补丁。

---

## 图片处理实现链路（textOnly / vision 子代理）

### textOnly 剥图（patch-d7a / d7b / d7c）

声明 `textOnly: true` 的模型（如 deepseek-v4-flash）自动剥图，四类情况：

| 场景 | 处理 |
|------|------|
| ① 用户上传/粘贴/截图的图片 | **剥掉图片字节，保留文件路径**：patch-d7c 让 Cursor 原生把图片路径拼进用户消息的 `<image_files>` 文本块（模型可用 Read 工具自行读图），patch-d7b 在**扩展 Ume 请求体改写器**里把字节部件（`image_url` / `image` / `input_image` / `output_image`）从请求体剥掉 |
| ② generate_image 工具结果 | 不处理（天然返回文件路径文本） |
| ③ READ_FILE_V2 读图 | 不处理（Cursor 已自行剥离） |
| ④ 工具/MCP 返回的图片 | **图片参数直接丢弃**（base64 藏在工具结果 JSON 串或 content parts 里）——d7b 对 `tool`/`function`/`function_call_output` 消息做 `JSON.parse` 后过滤 image 类条目再重新 stringify |

链路：
- 渲染进程 patch-d7a：仅当配置模型条目 `textOnly:true` 时，向
  `l.requestedModel.parameters` 注入 `__cd_text_only` 标记参数
  （与 `__cd_direct`/`reasoning` 同通道；非 textOnly 模型完全不动）
- 扩展 patch-d7c：Vae 构造时按标记把 `enableImageFiles:true` 传下去 → Cursor 原生
  在用户消息里生成 `<image_files>` 文本块（含每张图的原始文件路径），**只丢字节不丢路径**
- 扩展 patch-d7b（Ume 请求体改写器开头，patch-d5e 之前）：命中标记（或会话记忆，
  见下）时过滤图片部件、纯图消息补文本占位避免空 content、工具结果 JSON 内嵌图
  直接丢弃；并解析 `<image_files>` 块里的路径存入会话记忆；处理完移除标记
- 扩展 patch-d7g（vision 子代理绑定）：在 i5（子代理模型解析，client/server 共用）
  返回处，仅当子代理类型为 `vision` 且父模型（textOnly）会话记忆命中（有图片路径
  且有 `defaultVisionModel`）时：把子代理模型覆盖为视觉模型、并把 `<image_files>`
  路径块追加进子代理任务 prompt

**工具轮（tool-call 迭代）**：第二次及以后请求由 agent 循环在扩展内部重建，参数列表
为空（不带标记）。textOnly 是模型的**静态属性**，d7b 用会话记忆
（`globalThis.__cdTextOnlyModels`，按 model id 记录，1 小时过期，每次带标记的请求
自动刷新）：凡本会话出现过标记的模型，后续无标记请求按 model id 同样剥图——
否则转存的历史消息里的图片会在第二轮被重新序列化成 `image_url`，上游严格校验
schema 直接 400（NonRetriableError）。未声明 `textOnly` 的模型（含官方模型）不受影响。

### 子代理看图（内置 vision 子代理，自动分发）

- 不拦截/不改动任何原生子代理（explore/generalPurpose 等一律不换模型、不注路径）
- **patch-d7i**：在 `ln.computeAgentsDirs()` 里把内置目录
  `<扩展根>/agents`（即 `<app>/extensions/cursor-agent-exec/agents/`）unshift 到
  扫描数组最前；`patch-direct2.sh`/`patch-direct2-win.sh` 构建时自动把 `.cursor/agents/vision.md`
  复制进去 → 每次安装/构建后 vision 子代理**全局自动可用**，用户零手动操作
- 合并器按 name 去重、先到先得 → 子代理来源优先级：
  **内置（我们） > 项目 .cursor/agents > 用户 ~/.cursor/agents > 插件**
- d7b 在剥图时把 `<image_files>` 块里的图片路径解析出来存入会话记忆
  （`memory[model].paths`）；请求无 `<image_files>` 块且无 assistant tool_calls
  （新对话）时清除 paths（防跨会话串图）
- patch-d7g 在 i5 返回处：**仅当子代理类型为 `vision`** 且父模型（textOnly）记忆
  命中（fresh + vision；v2 不再要求 paths——无工作区导致无 `<image_files>` 路径块时
  也要保证子代理跑在视觉模型上）时：
  1. `resolvedModelId` 覆盖为配置 `defaultVisionModel`——子代理直接跑在视觉模型上；
  2. 记忆有 paths 时把 `<image_files>` 路径块追加到子代理任务 prompt——子代理据此用
     Read 工具读图，图片字节原样到达视觉模型（d7b 不剥非 textOnly 模型）；
  3. 每次覆盖时向 prompt 追加（去重）`[vision-rule]` 硬指令：禁止再派生子代理
     （与 patch-d7j 双重防环）
- 无图对话（记忆无 paths）或未配置 `defaultVisionModel` → 完全不动

### 视觉模型下隐藏 vision 子代理（patch-d7k）

- **需求**：当父模型 NOT textOnly（视觉模型，如 mimo-v2.5 直接作主 Agent）时，
  vision 子代理自动隐藏——模型在 Task 工具的可选 `subagent_type` 列表里看不到
  vision 类型，不会主动调用它（视觉模型自己就能看图）。
- **实现**：两层注入都在扩展 bundle：
  1. `[CD2-VISIONHIDE]` xpe.run 的 ipe 构造处：把当前请求父模型的 textOnly 状态
     写入 `globalThis.__cdCurTextOnly`（+ 按模型记 `__cdTextOnlyByModel`）；
  2. `[CD2-VISIONHIDE-VJ]` Vj（Task 工具子代理目录构建）三处 customSubagents
     处理点：当 `!__cdCurTextOnly` 时过滤掉 `name==="vision"` 的 custom subagent。
- **关键坑**：toolset builder 入参 `e.modelInfo` 可能为 undefined，不能以它做 key；
  改为读全局布尔 `__cdCurTextOnly`（xpe.run 先于 agent 循环执行，同一请求内时序正确）。
- **实测（E2E，问模型"Task 工具可选 subagent 类型"）**：
  - `deepseek-v4-flash`（textOnly）→ 5 个类型 **含 vision**（保留，仍需 vision 子代理读图）；
  - `mimo-v2.5`（视觉）→ 4 个类型 **无 vision**（generalPurpose/explore/cursor-guide/
    best-of-n-runner，隐藏生效）。

### 工具结果图片（vision 子代理读图的根因与修复，patch-d9b v2 + patch-d1 v2）

- **根因 1（图片字段被 AI SDK 改名）**：direct/ 链路绕过 Cursor 云端
  （`aiserver.v1` protobuf，原生支持工具结果图片），改走 `@ai-sdk/openai-compatible`
  provider 直连自定义端点。丢失链条：
  1. 工具执行器把 Read 读图结果构造成 tool-result part：`result` 只含文本
     （"Read image file: ..."）、`experimental_content` 保留完整 content 数组（含 base64 图片）；
  2. AI SDK streamText 内部消息转换把每个 tool-result part 的 `experimental_content`
     **改名为 `content`** 字段（图片未丢，只是换了字段名）；
  3. serializer `case"tool"` 只读 `e.result` 拼字符串，既不读 `experimental_content`
     也不读 `content` → 图片在最后一跳被丢。
- **修复 1（patch-d9b v2，只改 serializer）**：`case"tool"` 里从
  `e.experimental_content`（AI SDK 原始字段）**或 `e.content`（改名后字段）**取图片部件
  → 组装 data URL → 追加 `{role:"user", content:[{type:"text",text:"[image attached
  from tool result]"},...image_url]}`。对 textOnly 模型：该 user 消息的图片会被 d7b
  剥掉（行为不变）；对视觉模型：图片直接送达。
- **根因 2（子代理模型被重定向改写）**：vision 子代理（`model: inherit`）经扩展 i5
  解析后，模型以**裸名**（如 `mimo-v2.5`、无 `direct/` 前缀）到达渲染进程
  `AgentClientService.run()`。旧版 patch-d1 重定向（`cd-direct-redirect` 开关）把
  **所有**非 `direct/` 前缀模型无条件改写成 `direct/<defaultModel>`
  （deepseek-v4-flash，textOnly）→ 子代理跑在纯文本模型上，即使 d9b 修好了图片
  传递也看不到像素。
- **修复 2（patch-d1 v2，`[CD2-REDIR-KNOWN]`）**：重定向前先查配置 `models` 列表——
  命中（direct2 自有模型）→ 保留具体模型 `direct/<模型名>`；仅对配置外的模型
  （Cursor 官方等）才重定向到默认模型。子代理因此跑在 `direct/mimo-v2.5`（视觉模型）。
- **E2E 实测（干净 bundle，patch-direct2.sh 全量重建后）**：textOnly 主 Agent 带图 →
  vision 子代理路由到扩展 `final=direct/mimo-v2.5` → 子代理请求体
  `user=[image_url!,text,text]`（粘贴图直达）+ Read 后 `user=[text,image_url!]`
  （d9b v2 转换）→ 子代理正确描述：红色 PNG 返回"纯红色单色图像"、蓝色 PNG 返回
  "完全由均匀的蓝色填充"。

---

## 多档位 thinking 实现链路

模型选择器里每个 `direct/*` 模型带一个 **Thinking** 下拉（原生 enum 参数），
**显示哪些档位完全由配置文件决定**（模型 `thinkingLevels` → 顶层 `thinkingLevels` →
内置默认 5 档）。档位 → 上游请求体 `reasoning_effort` 一一对应：

| 档位 | UI 显示 | 上游请求 |
|------|---------|---------|
| `off` / `none` | Off | `reasoning_effort: "none"` |
| `enable` / `on` | Enable | `reasoning_effort: <defaultReasoning 或 medium>` |
| `minimal` | Minimal | `reasoning_effort: "minimal"` |
| `low` | Low | `reasoning_effort: "low"` |
| `medium` | Medium | `reasoning_effort: "medium"` |
| `high` | High | `reasoning_effort: "high"` |
| `xhigh` | Extra High | `reasoning_effort: "xhigh"` |
| `max` | Max | `reasoning_effort: "max"` |

- 默认档位解析（renderer patch-d5c）：模型 `defaultReasoning` 优先，否则档位列表里的
  `enable`（有则默认开思考）→ `medium`（没有则第一个），与 UI 下拉一致
- `off`/`enable` 别名大小写不敏感，适配只支持"开/关"两态的模型
- 档位列表为空 `[]` → 该模型不生成 Thinking 参数定义（下拉不出现）
- 实现链路：picker 参数 → `requestedModel.parameters`（proto）→ 扩展
  `Ume` fetch 改写器 [patch-d5e]（识别 renderer 注入的 `__cd_direct` 标记 +
  `reasoning` 参数 → 写 `reasoning_effort`）
- **thinking 内容显示**（Composer 里能看到思考过程）：上游流式返回
  `delta.reasoning_content` → 扩展 AI SDK zod schema [patch-d5h] 保留该字段 →
  chat doStream [patch-d5g] 转 `reasoning` chunk → agent 循环 → `reasoningContent`
  → renderer thinking 区（与第一方模型同一通道）

---

## 修复记录

| 问题 | 根因 | 修复 |
|------|------|------|
| 上游报 "Model direct/deepseek-v4-flash is not supported" (401) | `direct/` 前缀未剥离；扩展请求体改写器注入（patch-d5b）**不生效**（死代码，v1 的 thinking 实际是 relay 做的） | patch-d5c：在**渲染进程** `runLocalAgentInExtensionHost` 入口剥离前缀（改请求副本，最可靠） |
| thinking 开关不生效（无 `reasoning_effort`） | ① 注册的参数 id 是 `thinking`，而扩展原生改写器只认 `reasoning`/`effort`/`thought_level`；② 无匹配参数时改写器**提前 return**（patch-d5b 注入点在其后 → 死代码）；③ 未知模型（direct/*）`I()`/`v()` 匹配不到 → 反而 `delete reasoning_effort`；④ `"none"` 会被转成 undefined | 多档位方案：patch-d4 注册 `reasoning` enum（Off/Low/Medium/High/Extra High）+ patch-d5c 注入 `__cd_direct` 标记和默认 `reasoning=medium` + patch-d5e 在改写器**开头**注入 direct 分支（设 `reasoning_effort` 后移除参数 → 原生 early-return 不覆盖，"none" 也生效） |
| 模型选择器里点档位**毫无反应** | ModelPicker 的 `APm`：direct 模型 `variants=[]` → `EPm` 提前 return → fallback `e.variants[0]`=undefined → `o.parameterValues` 抛 `TypeError`，被 React 吞掉 | patch-d4b：`APm` 在 variants 空时**透传**用户选的参数（`parameters:[...(t||[]).filter(q=>q.id!==n),{id:n,value:i}]`）——实测：点击 Medium → 存储 `reasoning:medium` + 菜单 `Medium[✓]`；切 Off → `reasoning:none` |
| direct 模型打开 Thinking 档位**一个都不勾选**（默认与点过后均无勾选标记） | 渲染链 `kPm→Dhi`：direct 模型注册条目 `variants=[]` → `Uln` 直接 return、`Dhi` 里 `if(!u)return` → 兜底 `SPm(parameterDefinitions,[])` 因 `t.length===0` 直接返回 `[]` → picker 的 `currentValue` 永远 undefined（原生模型 variants 非空，Dhi 返回默认 variant 参数故默认勾选） | **patch-d4 v3**：direct 模型按 `thinkingLevels` 构造 variants（每档一个 variant，`parameterValues=[{id:"reasoning",value:档位}]`，默认档位标 `isDefaultNonMaxConfig`）→ `Uln/ZVc/Dhi/kPm` 与原生模型一致返回默认 variant：默认勾选默认档位（flash=high、mimo=medium）；点击档位走原生 `EPm` 匹配对应 variant（d4b 透传分支保留为兜底） |
| 排查多档位时**误判"Ume 扩展从未被调用"** | patch-d5e/d5f 的文件日志用 `(0,eval)("require")` 写日志，但在 CJS 模块里间接 eval 访问**全局作用域**，`require` 不是全局变量 → 每次抛 `ReferenceError` 被 catch 吞掉 → `cd2-reason.log` 从不出现，误以为扩展改写器没执行 | 改用 Node 22.3+ 官方 `process.getBuiltinModule("fs")`（扩展 host 是 Node v24）。修复后日志证实：Ume fetch **一直被调用**、`reasoning`/`__cd_direct` 参数**成功到达扩展**、`reasoning_effort` **正确写入请求体** |
| direct 模型 thinking 档位生效但 **UI 看不到 thinking 内容**（只能干等） | 上游确实返回 thinking（curl 实测 `delta.reasoning_content` 流式返回），但扩展 AI SDK 用 zod schema（`Ude`）解析流式 chunk，delta 只定义 `role/content/function_call/tool_calls`，**zod strip 未知字段** → `reasoning_content` 在解析层就被丢弃，doStream 永远拿不到 | 两层修复：**patch-d5h** 在 schema 的 delta 加 `reasoning_content:Yt.Yj().nullish()` 让它穿透解析；**patch-d5g** 在 chat doStream 把 `delta.reasoning_content` 转成 AI SDK 标准 `reasoning` chunk（agent 循环原生支持）→ 实测 UI 正常显示 thinking |
| Thinking 档位写死 5 档、所有模型一样 | patch-d4 把 enum 枚举硬编码进每个模型的 `parameterDefinitions`，与上游真实档位（models.dev `opencode-go` 各模型 effort 声明）不符 | **patch-d4 v2**：档位按配置动态生成（模型 `thinkingLevels` → 顶层 `thinkingLevels` → 内置默认）；**patch-d5c**：默认档位按配置解析（`defaultReasoning` → 列表 `medium` → 第一个）；默认配置精简为 2 个模型（deepseek-v4-flash + mimo-v2.5，真实 contextWindow + 真实档位），其余模型由用户在配置 JSON 自行添加 |
| Settings > Models 页 UI 布局错位、按钮无配色 | ① `C.trailing` 的 stylex hash 类含 `width:160px; max-width:160px`（原生下拉列的固定宽），内联 `flex:1` 顶不开 → 输入框/textarea 被压成 160px；② `ui-button` 类组合是幽灵样式（透明背景/透明边框）→ 按钮无填充色；③ label 无固定宽 → 三行左对齐参差；④ textarea 行的 label 垂直居中悬浮在 200px 高的输入框中间 | **patch-d6 v2**：trailing 内联 `flex:1 1 0%;max-width:none` 覆盖固定列宽；按钮改主题色 `--vscode-button-background` + hover；label `flex:0 1 210px;min-width:120px`（宽窗口 210、窄窗口收缩省略号）；textarea 行 label `align-self:flex-start` 顶部对齐；按钮行补占位 label 对齐输入列 |
| textOnly 模型（deepseek-v4-flash）带图发送 400，修复后**工具轮仍 400** | ① 图片以 selectedImages（字节）挂消息上，扩展侧转 image_url 时路径已丢，无法按模型区分；② d7b 只剥首请求（标记存在），工具轮请求由 agent 循环内部重建、**参数为空**，转存的历史消息里的图片在第二轮被重新序列化成 `image_url`，上游严格校验 schema 报 `unknown variant image_url`（NonRetriableError） | 三层修复：**patch-d7a**（渲染进程）textOnly 模型只注入 `__cd_text_only` 参数标记；**patch-d7c**（扩展）按标记把 `enableImageFiles:true` 传进 Vae → Cursor 原生生成 `<image_files>` 路径文本块（不丢路径）；**patch-d7b**（扩展 Ume 改写器）按标记剥图片部件/纯图补占位/工具 JSON 内嵌图，并加**会话记忆**（`globalThis.__cdTextOnlyModels` 按 model id 记录，1h 过期）——工具轮无标记请求按 model id 同样剥图。实测：首请求 `imgParts=0` + `hasImageFiles=true`，上游 200，回复正常渲染；vision 模型 mimo-v2.5 原样收图直接答"红色" |
| **node --check 对 40MB 级 bundle 只校验前 ~14KB**（深层注入的语法错误检测不到，此前"全过"是假阳性） | v8 对超长源码的惰性解析：workbench 只在 d6 UI 块（前 ~14.6KB）内真正检查；扩展 bundle 也只覆盖到 ~6MB | 新增 `scripts/syntax-check.cjs`：workbench 用 `vm.SourceTextModule`（ESM 全量解析）、main.js/扩展用 `vm.Script` 全量解析；patch-direct2.sh 的"node --check"替换为它 |
| ~~子代理读不到主 Agent 的图片（textOnly 模型下子代理无法识别图片内容）~~ **已解决（2026-08）** | 两个独立根因（均逐层探针核实）：① 子代理经扩展 i5 解析后模型以裸名到达渲染进程 `run()`，旧 patch-d1 重定向无条件改写成默认 textOnly 模型（WBRUN 探针：`mimo-v2.5 → final=direct/deepseek-v4-flash`）→ 子代理跑在纯文本模型上；② 即使跑在视觉模型上，扩展 serializer 的 `case"tool"` 丢弃工具结果图片（AI SDK 已把 `experimental_content` 改名为 `content`，serializer 两个都不读） | **patch-d1 v2（`[CD2-REDIR-KNOWN]`）**：重定向前查配置 `models` 列表，命中则保留具体模型（`mimo-v2.5 → direct/mimo-v2.5`），仅配置外模型重定向到默认；**patch-d9b v2**：serializer 从 `experimental_content` **或 `content`** 取图片转 `user(image_url)`。实测（干净 bundle）：vision 子代理路由 `final=direct/mimo-v2.5`，请求体 `user=[image_url!,...]`，红/蓝色测试图均正确描述 |
| **并行工具调用卡片一次性全蹦**（deepseek-v4-flash 一个 chunk 塞 N 个 tool_calls，patch-d8 名称到达即建卡） | 官方模型（Claude 等）**串行发射**工具调用，事件到达天然隔开 → 卡片一个个出现（与 API 快慢无关）；BYOK 并行模型同一 chunk 全量到达 → 渲染进程建卡入口无任何错峰，N 张卡同时蹦 | **patch-d11**：渲染进程 `AgentResponseAdapter` 建卡入口注入 1s 揭示调度器 `__cdStaggerReveal`——新 callId 出场时刻 = max(now, 上次出场+1000ms)；reveal 前到达的后续事件（started/completed）只缓存**最新状态**，到点以最新态建卡（快速完成的工具直接以完成态出场，正好填满 "Planning next moves" 空窗）；已出场 callId 即时 upsert。覆盖 partial/started/completed 三建卡路径；串行到达（间隔>1s）天然不干预，与官方行为一致；special tool（edit/askQuestion/terminal）走 specialToolHandlers 不受影响 |
| BYOK thinking 标题固定 "Thought"（官方 Codex 模型显示 markdown 标题） | 本地 agent 的 `config.thinkingStyle` 整包 zero 处赋值 → 恒为 undefined → 渲染进程 `convertAgentThinkingStyleToConversationThinkingStyle` 落到 DEFAULT → ThinkingLine `parseHeaders=false`，标题固定 | **patch-d11b v2**：扩展 consumeStream thinkingDelta 的 thinkingStyle **无条件改传 CODEX（枚举 2）**——`Q.thinkingDelta(t,2)`，覆盖 config 显式风格（渲染端对 GPT5 无专属分支，当前表现与 DEFAULT 相同）；一处发射点（子代理共用）全覆盖。渲染端有内容驱动回退：thinking 无 markdown 头时标题自动回退 "Thought"、正文原样，无需兜底代码。注意：只影响标题解析，展开/收起默认行为不变 |
| **thinking 思考 5s+ 内容也不展开**（CDP 实测复现：`aria-expanded="false"` + `data-closed`，组头 "Thinking"/"Thought" 是 activityGroup 的 loading/completed action，内容根本不渲染） | thinking 步骤被包进 activityGroup 行；**主 transcript 由 virtual plane 渲染，activityGroupControl 是 `Pe`（`isOpen=t.isRowExpanded(rowId)`，= expansionOverrides ?? defaultOpenWorkGroupRowIds，activityGroup 永不在默认展开集）**——composer 的 `Te` 不在渲染路径上（探针实测 `Te.isOpen` 0 调用）→ 组永远折叠，与流式无联动 | **patch-d12 v4**：E3 注入 `Pe.isOpen` 自动展开分支——组含 thinking 步骤（`items.some(step.type==="thinking")`，与库里 `hBc` 同款）&& `isStreaming===true`（组行 `Xvm` 构建，thinking 流式必 true）→ 返回 true；E1 同款逻辑注入 `Te.isOpen`（兜底其他视图）；E2 补传 CDt workGroup/notification 递归的 `activityGroupControl`。E2E 实测流式中组头 `aria-expanded=true`，完成后回落收起；用户显式展开/收起过一律尊重；纯工具组不受影响 |
| **渲染进程启动即崩（Class constructors cannot be invoked without 'new'）** | patch-d11 的 D1 注入原为 `*/` 后直接 `(function(){...})()`，而锚点 `,Y9s=class FRh{` 前是逗号链（`...wGu=class{...},Y9s=class FRh{...}`）→ 注入后变成 `wGu=class{...}(function(){...})()`，**class 表达式被当函数调用** | 注入改前导逗号 `*/,(function(){...})()` 作为逗号链独立操作数（vm 语法 + 真机启动 + 单测均验证） |

---

## 已验证（CDP 9223 实测）

- ✅ 注入全局：`__cdDirectEnabled` / `__cdSyncModels` / `__cdMcs` / `__cdContextWindows`
- ✅ `direct/*` 注册为正常模型：`getAvailableDefaultModels()` 返回
  **2 个 direct 模型**（deepseek-v4-flash、mimo-v2.5）+ 内置模型并存
- ✅ 档位按配置显示：`deepseek-v4-flash` = low/high/max（默认 high）、
  `mimo-v2.5` = low/medium/high（与 models.dev `opencode-go` 声明一致）
- ✅ UI：Models 页开关 + JSON 输入框 + 保存；改 JSON 加模型 → `direct/*` 实时出现
- ✅ 按模型路由：Auto 模型发送 → 走云路径（Cursor 服务器返回 "out of usage"）；
  `direct/*` → 本地路径（扩展 agent_exec 处理）
- ✅ **总开关打开时默认模型即 defaultModel（patch-d10，单测 11 用例全过）**：
  注入逻辑隔离单测覆盖——总开关开 + 存储 `"default"`(Auto)/从未选过 →
  `getModelConfig` 返回 `direct/<defaultModel>`；总开关关 / 已选具体模型 /
  多模型 ensemble / plan-execution → 完全不动。bundle 全量语法检查 + 构建通过；
  重启应用后生效（总开关开着时打开 Cursor，默认落在配置的 defaultModel 上）
- ✅ **工具卡片错峰（patch-d11，调度器单测 6 场景全过）**：
  `scripts/test-d11-stagger.cjs` 从 bundle 提取真实注入代码 + mock adapter 验证——
  并行 3 callId 出场间隔 0/1000/2000ms；快速完成（completed 先到）reveal 时以完成态
  建卡且只建一次；已出场 callId 事件即时 upsert；串行到达（间隔>1s）不干预；
  disposed 后 timer 不建卡；无 callId 兜底立即建卡。bundle 全量语法检查 + 构建通过
- ✅ **thinking 标题 markdown 解析（patch-d11b v2）**：扩展 consumeStream thinkingDelta
  的 thinkingStyle **无条件改传 CODEX**（`Q.thinkingDelta(t,2)`，所有模型/渠道统一
  Codex 观感；渲染端对无 markdown 头的 thinking 自动回退 "Thought"，无需兜底代码）；
  bundle 语法检查通过
- ✅ **thinking 组流式自动展开（patch-d12 v4，单测 16 场景全过 + E2E 实测）**：
  CDP 实测复现"thinking 5s+ 不展开"根因；E2E 实测流式中 4.9s/6.1s 组头
  `aria-expanded="true"` 自动展开；完成后回落收起（用户确认收起状态正确）。
  `scripts/test-d12-thinking-open.cjs` 提取 E1/E3 真实表达式 + mock 验证 16 场景全过
  （isStreaming 信号、think 结束回落、用户展开过保持、纯工具组不受影响、E2 结构断言）
- ✅ **direct/* 直连 E2E 实测**：composer 选 `direct/deepseek-v4-flash` 发送
  "请只回复四个字：直连成功" → 上游 DeepSeek 精确回复 **"直连成功"**
- ✅ **textOnly 自动剥图 E2E（无探针最终版）**：composer 选 `direct/deepseek-v4-flash`
  粘贴红色 PNG 发送 → 上游请求体 `imgParts=0`（图片字节全剥）+ 用户消息带
  `<image_files>` 路径文本块；上游 200，模型转用 shell 工具读路径/解码像素后回答
  "红色"；回复正常渲染（`agent-transcript-row-markdown`）
- ✅ **工具轮剥图**：带图消息首请求 200 后，agent 内部重建的工具轮请求（参数为空）
  靠 d7b 会话记忆按 model id 同样剥图，不再 400（此前 `unknown variant image_url`
  NonRetriableError）
- ✅ **vision 对照组**：`direct/mimo-v2.5`（非 textOnly）粘贴红色 PNG 发送 →
  图片字节原样直发上游，模型直接答 **"红色"**（1s 思考、无工具调用），不受剥图影响
- ✅ **vision 子代理模型绑定 E2E**：textOnly 主 Agent 带真实图片（640×960 PNG）+
  提示词要求 vision 子代理看图 → 主 Agent 调用 `subagentType:"vision"`，扩展日志
  `Using client-side subagent execution {"...","subagentType":"vision",
  "modelId":"mimo-v2.5"}` —— 新子代理直接跑默认视觉模型，explore/general 不受影响
- ✅ node --check 三个 bundle 全过（经典 + ESM 双模式）

---

## 关键调试经验

- **thinking 流式节奏验证（毫秒级探针结论）**：上游 → SSE 解析 → agent 循环
  逐 chunk 延迟中位 **8ms**、最大 69ms，**无任何攒批**。UI 上"一段一段蹦"是模型
  自身分段思考的节奏（想一段、顿一下、再想一段），与第一方模型体验一致；
  用双探针（SSE 层 + agent 层时间戳）对比即可证伪"网络积压"假设。
- **workbench 的 `package.json` 是 `"type":"module"`**：`node --check` 对 bundle 内文件
  按 ESM 解析；注入代码必须同时兼容经典 script 与 ESM 两种解析（本次 d4 少一个 `}`
  导致 ESM 解析 "Missing catch or finally after try"、bundle 路径 node --check 全挂，
  但 /tmp 副本（无 package.json）却通过——排查时先确认模块类型）。
- `computeAvailableDefaultModels` 里 `t` 是 `const`：注入不能用 `t=t.concat(...)`，
  要在 return 处合并（`__dm4&&__dm4.length?t.concat(__dm4):t`）。
- **AI SDK 流式解析用 zod schema，未知字段会被 strip**：上游返回的 `reasoning_content`
  在 schema（`Ude`）里没定义 → 解析时直接丢弃。排查"上游返回了但扩展看不到"类问题
  时，先在 schema 层（而非消费层）验证字段是否存活；调试探针要插在 schema 解析**之后**，
  否则看到 undefined 会误判上游没返回（本次 A 探针先插在 doStream，拿到全 undefined，
  实为 schema 已剥离）。
- **调查一律用美化后的代码，禁止直接读压缩 bundle**：`./scripts/beautify.sh`
  用 prettier 把三个 bundle（extension / workbench / electron-main）美化到 `debug/*.pretty.js`
  （约 8 秒 / 18MB）。**所有 grep / sed / Read / 结构定位一律只针对美化版**，
  避免被单行压缩代码误导；读压缩 bundle 之前先问自己一句"美化版定位过了吗"。
  唯一例外：patch 注入用的锚点字符串必须取自**压缩版原文**（精确匹配），
  但锚点所在的结构/函数体一律先经美化版理解清楚，再到压缩版里搜唯一片段。
- **临时探针是最高危的调试手段**：往改写器 return 处注入探针会改变语法/返回值
  （本 fork 曾在 Ume 改写器 return 处注入日志探针，导致请求返回值变成 undefined、
  POST 变无 body GET、上游 404 "Not Found"、全模型不可用）。**探针只在 /tmp 副本上打，
  绝不打进 app 内 bundle**；调查结束立即恢复干净 bundle 并重新签名。
- **怀疑回归时先比对备份**：`backups/<ts>/main.js.agent-exec.pre-<patch>` 是每个补丁
  应用前的原文，先用 `scripts/beautify.sh` 美化 + `diff` 定位是哪一次改动引入的，
  而不是再叠一个新补丁。
- **渲染补丁"应用了却不生效"先查 bundle 选择**（Windows）：见上方
  [glass bundle 坑](#windows-特有坑glass-bundle)——控制台报错栈露出真实 bundle 路径，
  `grep` 标记区分哪个 bundle 被打补丁，CDP `document.scripts` 确认加载入口。
- **全新 profile 必须先保存配置**（Windows/mac 一致）：patch-d4 的模型注册读
  `window.__cd2Cfg()`，无配置时返回 null → 不注册任何 direct 模型。首次打开
  Settings > Models 时 JSON 预填默认配置，点保存即写入（`cd-direct-config`）。

---

## 已知问题（不打算解决）

- **无工作区（未打开文件夹）时，贴入的图片无法生成 `<image_files>` 路径块**：
  Cursor 原生逻辑要求 `workspacePaths.length > 0` 才会拼路径文本；无工作区时
  textOnly 模型拿不到可读路径，会如实说明。有意保留，不做处理。

---

## TODO（按序解决）

- [x] **Chat 区模型选择小列表显示 Thinking 档位（Max/Hi/…）而不是真正的模型名**：
      已修（patch-d4 v3）：variant `displayName` 从档位名改为模型 id（`direct/` 前缀保留，
      便于识别 Provider），对齐原生 `oHi` 约定（variant displayName = 模型展示名）；
      档位仍由 Thinking 下拉选择。
- [x] **thinking 档位参数未流动**：已验证**主请求正常流动**（`cd2-reason.log` 实证
      `reasoning_effort=high` 每次下发；探针抓到的 `n=[]` 是智能模式分类器请求，非主请求）。
- [x] **需求缩减为两点，均已完成**：
      A=预制 vision 子代理（vision.md + d7i/d7g/d7j，随构建分发）；
      B=textOnly 模型剥掉发向服务器的图片参数（d7a 标记 + d7b Ume 改写器过滤，
      **隔离测试通过**：textOnly 剥图/纯图补占位/记忆命中；vision 模型不剥；参数清理正确）。
- [x] **patch-d9（工具结果图片 → 追加 user 消息）移除**：确认无效（图片在工具轮
      `ue` builder 处已被替换成纯文本，`experimental_content` 到不了 serializer），
      已从 patch-direct2.sh 与 bundle 还原。
- [x] **vision 子代理读图修复（patch-d9b v2 + patch-d1 v2）**：
      - 根因 1（图片字段被改名）：AI SDK streamText 内部转换把 tool-result part 的
        `experimental_content` **改名为 `content`**，serializer 两个都不读 → 图片在
        最后一跳被丢。patch-d9b v2 从 `experimental_content` **或 `content`** 取图片
        转 `user(image_url)`（隔离测试 + E2E 均过）。
      - 根因 2（子代理模型被改写）：渲染进程重定向把裸名 `mimo-v2.5` 无条件改写成
        默认 textOnly 模型 → 子代理跑在纯文本模型上。patch-d1 v2（`[CD2-REDIR-KNOWN]`）
        对配置内模型保留具体模型（`direct/mimo-v2.5`），仅配置外模型才重定向默认。
- [x] **E2E 实测（干净 bundle 全量重建后）**：textOnly 主 Agent 带图 → vision 子代理
      路由 `final=direct/mimo-v2.5` → 子代理请求体 `user=[image_url!,text,text]` +
      Read 后 `user=[text,image_url!]`（d9b v2 转换）→ 子代理正确描述图片内容
      （红色 PNG → "纯红色单色图像"；蓝色 PNG → "完全由均匀的蓝色填充"）。
- [x] **视觉模型下隐藏 vision 子代理（patch-d7k）**：非 textOnly 父模型（如
      mimo-v2.5）在 Task 工具可选 `subagent_type` 里看不到 vision 类型、不会主动调用。
      实测：textOnly 模型列表含 vision（5 个类型）、视觉模型列表不含（4 个类型）。
      详见 README/上文"视觉模型下隐藏 vision 子代理"小节。
- [ ] **（Windows 移植后待补）**：Windows 端 CDP 验证清单与单测脚本在 patch-direct2-win.sh
      下逐一回归；`backups/` 同样按构建时间戳累积。
