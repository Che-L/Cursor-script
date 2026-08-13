# 调查记录：composer 顶部 "Get faster responses" 引流 banner

> 状态：**调查完成，已处理**（2026-08-11 patch-d9d 已实施）
> 本文中 `debug/workbench.pretty.js:<行号>` 引用为调查时的美化产物；该目录已被清理，
> 需要核对行号时用 `./scripts/beautify.sh` 可再生成（构建目录，未入库）。
> 结论一句话：Cursor 新用量政策（slow pool 慢速池）的引流 UI，纯服务端驱动；
> 对 direct2 用户（direct/ 直连）**零实际影响**，纯噪音，且没有关闭按钮。

---

## 0. 处理记录（2026-08-11，patch-d9d 已实施）

- **方案**：视觉层隐藏——banner 根元素模板加内联 `style=display:none`，零逻辑改动
- **改动**：`RZf=Fe("<div class=usage-limit-policy-banner>...")`
  → `RZf=Fe("<div class=usage-limit-policy-banner style=display:none>...")`
- **文件**：`patches2/patch-d9d-hide-slowpool-banner.py`（幂等 `[CD2-HIDESLOWPOOL]`，
  锚点唯一性校验 + 重跑 skip 已验证），`patch-direct2.sh` / `patch-direct2-win.sh` workbench 段均已加入
  （Windows 2026-08 移植时同步挂载）
- **安全范围**：只藏 composer slow pool banner；HARD_BLOCK / AUTO_SWITCH / credit grant
  提示在不同组件渲染，不受影响
- **验证**：bundle 注入就位（grep 确认）、三个 bundle 语法检查全过、patch-direct2.sh /
  patch-direct2-win.sh 重跑全部 skip、checksums 已更新（mac 另做 ad-hoc 签名）
- **生效方式**：重启 Direct2（mac `run2.sh` / Windows `run2-win.sh`）后生效

---

## 1. 现象

- composer 顶部持续显示一个 banner，文本 "Get faster responses"
- DOM class：`usage-limit-policy-banner usage-limit-policy-banner-minimized`
- 没有关闭（X）按钮
- 用户自述：昨天还没有，今天开始一直显示；之前额度用完是直接不给用（hard block），
  现在好像变成"可以无限用但限速"

## 2. 结论速览

| 问题 | 结论 |
|------|------|
| 这是什么 | Cursor 新用量政策 UI（实验名 `limit_hit_ui_2026_06`） |
| 是不是"无限用但限速" | 是——`isInSlowPool=true` 进入慢速池：不再硬断，网关服务端延迟 + 升级引流 |
| 对 direct/ 直连有没有实际影响 | **没有**。direct/ 请求不经过 Cursor 网关；`slownessMs` 只是 UI 倒计时显示，客户端无任何节流 |
| 为什么没有叉 | 代码里该组件就没有 dismiss 控件；`dismissible` 字段只作用于另一个气泡组件（`vKf`） |
| 为什么昨天没有今天有 | 纯服务端驱动：状态每 10s 拉一次，服务端对账号返回的 `isInSlowPool` 变了，App 代码没变 |

## 3. 数据流（代码证据）

来源：`workbench.desktop.main.js` 渲染进程 bundle（美化版 `debug/workbench.pretty.js`）

1. **服务**：`usageLimitPolicyStatusService`（`debug/workbench.pretty.js:691029` 起）
   - 每 ~10s（`CACHE_DURATION = 10*1000`）调 Cursor 服务器
     `getUsageLimitStatusAndActiveGrants()` 拉状态
   - 服务端返回：`isInSlowPool`、`stage`（`kk` 枚举：`UNSPECIFIED`/`AUTO_SWITCH`/`SLOW_POOL`/`HARD_BLOCK`）、
     `slownessMs`、`errorTitle`、`errorDetail`、`dismissible`、`primaryButton` 等
   - `stage` 枚举定义见 `debug/workbench.pretty.js:620622`（`aiserver.v1.LimitHitStage`）
2. **渲染**：composer banner 组件 `$Zf`（`debug/workbench.pretty.js:1116039` 起）
   - 标题：`status.isInSlowPool === true` 时返回 `"Get faster responses"`（`BZf`，1116039）
   - 旧的 hard block 文案：`"You're paused until your usage resets."`（`pMu`）、
     `"You are out of usage. Switch to Auto or add usage to continue."`（`mMu`）
   - 各 plan 升级文案（`NZf`/`OZf`/`FZf`，1116051-1116085）：
     FREE → "Upgrade for extended usage & faster responses"；PRO → "Upgrade for 3x"；等

## 4. 隐藏方案（摸底完毕，未实施）

- **目标锚点**（正式 bundle 已确认唯一）：
  - `isInSlowPool:r?.isInSlowPool??!1`（`performFetch` 里构造 status 对象处）
  - 背景：`a={isInSlowPool:r?.isInSlowPool??!1,errorTitle:...,stage:r?.stage??kk.UNSPECIFIED,...}`
- **方案 A（推荐）**：在 `performFetch` 构造 `a` 后强制 `a.isInSlowPool=!1`，
  并仅当 `stage` 为 SLOW_POOL 时置回 `kk.UNSPECIFIED` —— banner/气泡/慢速倒计时全消失，
  HARD_BLOCK（真实阻断）等保留
- **方案 B（保守）**：只让 composer 引流 banner 不渲染，其余（真 hard block、credit grant 等）原样保留
- 新增补丁文件按现有惯例命名：`patches2/patch-dX-hide-slowpool-banner.py`，
  挂到 `patch-direct2.sh` 的 workbench 补丁段
- 注意：此为 Cursor 官方 UI，非本 fork 引入，补丁需随 bundle 更新重新验证

## 5. 待办（用户后续决定）

- [x] 决定是否打隐藏补丁（方案 A / B / 不动）→ **已选"直接 display:none"（视觉层，见第 0 节 patch-d9d）**
- [ ] 重启 app 验证 banner 消失

## 5b. 用户账号实证（2026-08-11 用户反馈）

- 用户为 **Pro 套餐**，当月 included usage（双池）**全部耗尽**，设置的 on-demand/spend limit **也已超出**
- 之后才看到 "Get faster responses" banner（即服务端 `isInSlowPool:true`）
- 含义：**该账号实际处于 slow pool 状态**（不是硬阻断）——与官方 2026-07-14 说法
  （"Pro 额度耗尽 = 阻断到月度重置"）矛盾，说明 Cursor 正在把部分账号从"硬阻断"
  切换为"慢速池继续用"，且伴随升级引流（实验 `limit_hit_ui_2026_06`，2026-06 上线，
  论坛 7 月也有 Pro 用户报告类似现象：t165495、t164062、t158471）
- 对 direct2 影响依旧为 **零**：direct/ 直连 = BYOK 等价物，官方确认 BYOK 无 slow pool（t166068）

## 6. 参考资料（代码位置）

| 内容 | 位置 |
|------|------|
| 服务实现 | `debug/workbench.pretty.js:691029` 起（`usageLimitPolicyStatusService`） |
| banner 组件 | `debug/workbench.pretty.js:1116039` 起（`$Zf`） |
| "Get faster responses" | `debug/workbench.pretty.js:1116039`（`BZf`） |
| stage 枚举 | `debug/workbench.pretty.js:620622`（`LimitHitStage`） |
| 慢速倒计时 UI | `debug/workbench.pretty.js:1135398` 附近（仅显示，非节流） |
| dismissible 气泡 | `debug/workbench.pretty.js:1107557`（`vKf`，本 banner 不用） |

---

> 本文是专项调查记录。项目整体说明见 [README](README.md)，
> 实现细节见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

---

# 附：政策背景调查（2026-08-10 补充，官方来源）

## A. 结论速览（回答"是不是真无限、什么时候出的、官方说明、是否灰度"）

| 问题 | 结论 |
|------|------|
| **是真的"无限用但限速"吗** | **不是无限**。slow pool 只是"额度耗尽后的免费慢速回退"，不是新套餐；速度取决于负载、峰值可能完全不可用。Pro 及以上额度用完是**直接阻断**（不降速），Free/额度耗尽时才进 slow pool |
| **什么时候出的政策** | slow pool 机制**一直存在**（至少 2025 上半年，官方员工 2026-03 明确"不是新规则"）；"Get faster responses" **banner UI 是 2026-05~06 新增的实验**（实验名 `limit_hit_ui_2026_06`） |
| **官方有发说明吗** | 无专门 changelog；政策在 4 篇官方博客 + 论坛员工回复里说明（见 B） |
| **算是灰度吗** | **banner UI 是灰度**（实验 `limit_hit_ui_2026_06` + kill switch `limit_hit_ui_kill_switch`，可服务端开关）；**slow pool 机制本身不是灰度**，是老机制 |
| **对 direct2 用户** | **零影响**。官方员工 2026-07-18 确认：**BYOK（自定义 Base URL）没有 slow pool**，慢速池只作用于用 Cursor 自己 API key 的请求。direct2 = 扩展直连自定义端点，等价 BYOK，慢速池完全绕开 |

## B. 官方来源（时间线）

1. **2025-06-16** `Updates to Ultra and Pro`（Michael Truell）
   - Pro 从"500 请求/月"改为 "$20 API 用量/月"；**Auto 模式 = "Unlimited usage"**（无限）
   - 附 07-04 澄清文："unlimited usage was only for Auto and not all other models"
2. **2025-07-04** `Clarifying our pricing`（cursor.com/blog/june-2025-pricing）
   - 用量是"月度信用池"，耗尽后"我们仍给一小段宽限期"
3. **2025-08-12** `Updates to Teams and Auto`（cursor.com/blog/aug-2025-pricing）——**无限 Auto 取消**：
   - "Auto was unlimited for individuals since June 2025"（承认为期两个月的无限 Auto）
   - 9-15 后续费起，**Auto 计入 included monthly usage（按 token 计价）**，不再是无限
4. **2026-02-11** `Increased usage for agents`（cursor.com/blog/increased-agent-usage）
   - 引入**双用量池**：First-party models pool（Auto/Composer 1.5，大幅提升限额）+ API pool
5. **论坛员工回复（deanrie，官方人员）**：
   - 2026-03-10："The slow pool has always been part of how included usage works on all plans"（slow pool 一直是套餐机制，不是新规则）
   - 2026-04-20（t158471）：Free 额度耗尽后 Auto 仍可用，走 **slow queued pool**，usage 页标记 Free、不计费；速度取决于负载，峰值可能完全不通
   - 2026-06-01（t162049，关于本 banner）："Get faster responses" **不是广告，是用量限制指示器**；额度耗尽时出现，**故意没有关闭按钮**；换模型/新对话/额度恢复后自动消失
   - 2026-07-14（t165495）：**Pro 额度耗尽 = 直接阻断到月度重置**（不降速），提示 "Set a new on-demand limit to continue"
   - 2026-07-18（t166068）：**BYOK 没有 slow pool**，慢速等待只作用于 Cursor 自己 API key 的请求；旧 500 请求限额也不影响 BYOK
   - 2026-07-29（t166740）：双池都 100% 且 on-demand off → 官方不保证任何免费用量

## C. 关键事实（banner 与 slow pool 的关系）

- 用户看到的 "Get faster responses" = 服务端 `isInSlowPool:true` 的**指示器**（不是活动/广告）
- 服务端字段：`isInSlowPool` / `stage`（UNSPECIFIED/AUTO_SWITCH/SLOW_POOL/HARD_BLOCK）/ `slownessMs`
- Free/额度耗尽 → SLOW_POOL：可继续用但慢（服务端延迟）
- Pro 额度耗尽 → 官方文档行为是 HARD_BLOCK（阻断），但用户账号看到 SLOW_POOL 说明**该账号目前处于 slow pool 状态**
- 与我们 fork 的关系：direct/ 请求 = 自定义端点（BYOK 等价物），**不受 slow pool 影响**，banner 纯属噪音

## D. 相关论坛主题（可复查）

- t162049：Unable to close Pro+ advertisement banner（2026-05-31，官方回复"不是广告是限额指示器"）
- t165495：Pro quota exhausted — 官方确认 Pro 耗尽直接阻断
- t158471：Free 额度耗尽后 slow pool 行为（官方多轮说明）
- t166740：双池 + on-demand off 后无免费用量保证
- t166068：BYOK 没有 slow pool（官方确认）
- t116395：Pricing Megathread（2025-07，官方答疑）
- t164062：Auto 月度限额（2026-06，官方：Auto 不是独立无限计划）
