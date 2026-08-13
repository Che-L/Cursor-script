# Cursor-script

> 本项目 fork 自原作者仓库 [CasingAI/cursor-direct-2](https://github.com/CasingAI/cursor-direct-2)。
> 本仓库（Cursor-script）在原版基础上做了定制/移植，功能与用法见下文。

**Cursor Direct 2** —— 把 Cursor 变成"直连你自己的 AI 端点"的编辑器：不用后台服务、不用配置文件，
在一个 JSON 输入框里填上你的 OpenAI 兼容端点，模型就以 `direct/*` 前缀出现在
Cursor 的模型选择器里，选中后请求**直接发到你的端点，绕过 Cursor 官方服务器**。

官方内置模型与 `direct/*` 模型并存于同一个选择器——用你的模型免额度、不限速；
用 Cursor 官方模型走原样路径（需要 Cursor 账号）。两者随时切换，互不影响。

## 它能做什么

- **直连 BYOK 体验**：你的模型以"正常模型"形态存在，选择、切换、上下文显示全部原生，无任何中间服务
- **多档位 thinking**：每个模型可配置 Thinking 下拉档位（Off / Low / High / Max…），思考过程在 Composer 里直接可见
- **textOnly 自动剥图 + vision 子代理看图**：纯文本模型自动剥掉图片字节（只留路径），带图时会自动路由到视觉模型子代理读图
- **默认模型**：总开关打开后，打开 Cursor 默认落在你配置的模型上，而不是官方 Auto
- **多供应商 + 5 个 API Key 槽位**：不同模型可各用各的端点/密钥，或共用一个
- **模型级系统提示词**：每个模型可额外注入一段 system prompt
- **零残留**：所有配置/开关存浏览器 `localStorage`，关掉开关即恢复原生行为

## 平台支持

| 平台 | 状态 | 构建 | 启动 |
|------|------|------|------|
| macOS | ✅ 原生 | `patch-direct2.sh` | `run2.sh` |
| Windows | ✅ 2026-08 移植 | `patch-direct2-win.sh` | 主安装方式直接启动普通 Cursor；副本方式 `run2-win.sh` |

## 快速开始

### macOS

```bash
# 1) 从原版拷贝（或已有 Direct2 则跳过）
ditto /Applications/Cursor.app ~/Applications/CursorDirect2.app
# 2) 打补丁
cd cursor-direct && ./patch-direct2.sh
# 3) 启动（CDP 9223）
./run2.sh --remote-debugging-port=9223 <项目路径>
```

### Windows

```bash
# 0) 前提：Python 3.11+、Node 20+（构建时需要）；打补丁前先关闭正在运行的 Cursor
# 1) 打主安装（D:/PROGRAM/cursor 本体 → 启动普通 Cursor 即 Direct2；会禁用自动更新）
cd D:/Project/cursor-direct-2 && APP="D:/PROGRAM/cursor" ./patch-direct2-win.sh
#    或打独立副本（原版完全不动，副本禁用自动更新）：
#    cp -r D:/PROGRAM/cursor D:/PROGRAM/cursor-direct2 && ./patch-direct2-win.sh
# 2) 启动
#    主安装方式：直接启动普通 Cursor 即可（无需 run2-win.sh）
#    副本方式：./run2-win.sh [--remote-debugging-port=9223]
```

> 打副本而不是原位打补丁，是为了：原版可随时回退、不受 Direct2 改动影响；副本禁用
> 自动更新，补丁不会被覆盖。打主安装则牺牲这两点，换来"启动普通 Cursor 即 Direct2"。

### 首次使用（两平台相同）

1. 打开 **Settings > Models**，在 **API Key 1** 输入框填入你的端点密钥（默认配置用 key1；共 5 个 Key 槽位）
2. 新建对话，模型选择器选 **DeepSeek V4 Flash**（纯文本主模型）或 **MIMO 2.5**（视觉模型）
3. 发送即直连你的端点；**Thinking** 下拉可切换档位

> ⚠️ Windows 有一个著名的坑（glass bundle）：补丁打了却可能"全部失效"。构建脚本已
> 自动处理（patch-d0/d14/d15），但如果你发现注入不生效，先查
> [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#windows-特有坑glass-bundle)。

## 配置（Settings > Models 页 JSON 输入框）

```json
{
  "providers": [
    { "id": "p1", "endpoint": "https://opencode.ai/zen/go/v1", "key": "key1" },
    { "id": "p2", "endpoint": "https://another.endpoint/v1",    "key": "key2" }
  ],
  "models": [
    { "name": "DeepSeek V4 Flash", "id": "deepseek-v4-flash", "provider": "p1",
      "contextWindow": 272000, "thinkingLevels": ["low", "high", "max"],
      "defaultReasoning": "high", "textOnly": true, "prompt": "你是...（可选，注入系统提示）" },
    { "name": "MIMO 2.5", "id": "mimo-v2.5", "provider": "p1",
      "contextWindow": 272000, "thinkingLevels": ["low", "medium", "high"] },
    { "name": "DeepSeek V4 Flash (备用)", "id": "deepseek-v4-flash", "provider": "p2",
      "thinkingLevels": ["low", "high", "max"] }
  ],
  "defaultModel": "DeepSeek V4 Flash",
  "defaultVisionModel": "MIMO 2.5"
}
```

关键字段（旧格式 `endpoint`+`models` 会自动迁移，不丢配置）：

- **providers**：供应商列表。`id` 必填且唯一；`key` 可选，取 `"key1"`~`"key5"`（缺省 key1），决定该供应商用面板里哪个密钥输入框
- **五个 API Key 输入框**：Settings > Models 页的独立密码框，分别存 `cd-direct-api-key-1` ~ `5`，不进配置 JSON；请求时按模型所属 provider 取对应密钥
- **model 的 name 与 id**：`name` 是**显示名**（选择器里展示、必须唯一）；`id` 是**真实模型号**（请求时写给上游，未填回退为 name）。同一个 `id` 可以配多条不同配置（不同 name / provider / 档位），比如"主用档位高"和"备用供应商"各一条
- **prompt**（可选）：该模型的系统提示追加内容，请求时注入到 system 消息末尾
- **defaultModel / defaultVisionModel**：引用模型的 **name**。`defaultModel` 缺省取第一个模型；`defaultVisionModel` 缺省取第一个非 textOnly 模型
- **contextWindow**：上下文窗口大小（未填按内置映射兜底）
- **thinkingLevels / defaultReasoning**：见下方"多档位 thinking"
- **textOnly**：`true` 声明纯文本模型（不支持图片输入），见下方"图片处理"
- **保存即生效**；把输入框清空后点保存 = 一键恢复默认配置（API Key 独立存储不受影响）

## 图片处理（textOnly 模型）

声明 `textOnly: true` 的模型（如 DeepSeek V4 Flash）自动剥图，四类情况：

| 场景 | 处理 |
|------|------|
| ① 用户上传/粘贴/截图的图片 | **剥掉图片字节，保留文件路径**：拼进用户消息的 `<image_files>` 文本块，模型可用 Read 工具自行读图 |
| ② generate_image 工具结果 | 不处理（天然返回文件路径文本） |
| ③ READ_FILE_V2 读图 | 不处理（Cursor 已自行剥离） |
| ④ 工具/MCP 返回的图片 | **图片参数直接丢弃** |

**子代理看图**：textOnly 主 Agent 带图时，调用 `subagentType:"vision"` 会自动路由到
配置的 `defaultVisionModel`（如 MIMO 2.5）读图，图片字节原样送达视觉模型。视觉模型
作主 Agent 时 vision 子代理自动隐藏（自己就能看图）。内置 vision 子代理随构建自动
分发，无需手动添加。

## 多档位 thinking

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

- `off`/`enable` 别名大小写不敏感，适配只支持"开/关"两态的模型
- 档位列表为空 `[]` → 该模型不显示 Thinking 下拉
- `defaultReasoning` 是未手动选档位时的默认档位（未填自动取 `enable` → `medium`）
- 上游流式返回 `reasoning_content` 时，思考过程会在 Composer 里显示
- 档位只是"声明"，最终生效取决于上游模型对 `reasoning_effort` 的处理

## 模型清单（OpenCode Go 真实数据）

默认配置只含两个模型：**DeepSeek V4 Flash**（纯文本主模型）+ **MIMO 2.5**（视觉模型）；
其他模型可在配置 JSON 的 `models` 里自行添加。

| 模型 | 上下文 | 默认档位 |
|------|--------|---------|
| deepseek-v4-flash | 272K | `low` / `high` / `max`（默认 high，`textOnly: true`） |
| mimo-v2.5 | 272K | `low` / `medium` / `high` |

> 上下文 >272K 的统一按 272000 截断，配置里直接写 `272000` 即可。

## 已知限制

- 内置模型走云路径依赖 Cursor 账号（登录但有额度限制时返回 "out of usage"）
- **无工作区（未打开文件夹）时贴入的图片无法生成 `<image_files>` 路径块**：Cursor
  原生逻辑要求打开文件夹才会拼路径，textOnly 模型拿不到可读路径（有意保留，不处理）
- textOnly 剥图 + 子代理看图仅覆盖本地 agent 路径；explore 等其他子代理保持原生行为
- 多档位 thinking 的"档位"只是声明，是否真正生效取决于上游模型支持

## 文档索引

| 文档 | 内容 |
|------|------|
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | 实现细节：架构、补丁清单、glass bundle 坑、图片/thinking 链路、修复记录、调试经验、TODO |
| [NOTES-usage-limit-banner.md](NOTES-usage-limit-banner.md) | "Get faster responses" 引流 banner 调查记录（patch-d9d 已隐藏） |

## 目录

```
cursor-direct/
├── patches2/          # patch-d0..d15 + 搬移的 patch-03/09/13
├── patch-direct2.sh   # macOS 构建脚本（幂等；APP= 可指定主安装/副本）
├── run2.sh            # macOS 启动（独立 user-data-dir）
├── patch-direct2-win.sh # Windows 构建脚本（幂等；APP= 可指定主安装/副本）
├── run2-win.sh        # Windows 启动（独立 user-data-dir）
├── scripts/           # seed 配置种子 + syntax-check + 单测
├── docs/
│   └── DEVELOPMENT.md # 实现细节
├── NOTES-usage-limit-banner.md  # slow pool banner 调查记录
└── backups/           # 每次构建前的备份
```
