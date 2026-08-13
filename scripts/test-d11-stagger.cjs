#!/usr/bin/env node
/**
 * Direct2 patch-d11 调度器逻辑单测（不启动 app）：
 * 从当前 workbench bundle 提取 [CD2-STAGGER-DEF] 注入的 __cdStaggerReveal 源码，
 * 在 mock 环境（假 adapter + 立即执行的 yp + 真实 setTimeout）里跑 5 个场景。
 *
 * 用法: node scripts/test-d11-stagger.cjs
 * 通过标准: 全部场景断言通过后 exit 0；任一失败打印 FAIL 并 exit 1。
 */
const fs = require("fs");
const path = require("path");

const WB = path.join(
  process.env.HOME,
  "Applications/CursorDirect2.app/Contents/Resources/app/out/vs/workbench/workbench.desktop.main.js",
);
const src = fs.readFileSync(WB, "utf8");
const m = src.match(
  /\/\*\[CD2-STAGGER-DEF\]\*\/,?\(function\(\)\{function __cdStaggerReveal[\s\S]*?window\.__cdStaggerReveal=__cdStaggerReveal\}\)\(\)/,
);
if (!m) {
  console.error("FAIL: [CD2-STAGGER-DEF] helper not found in bundle");
  process.exit(1);
}
console.log("[ok] extracted helper from bundle (%d chars)", m[0].length);

const window = {};
function yp(fn) {
  fn();
}
const __make = new Function("yp", "window", m[0].replace(/^\/\*\[CD2-STAGGER-DEF\]\*\/,/, "/*[CD2-STAGGER-DEF]*/") + ";return window.__cdStaggerReveal");
const __cdStaggerReveal = __make(yp, window);

function makeAdapter() {
  const bubbles = new Map();
  return {
    disposed: false,
    _bubbles: bubbles,
    _events: [],
    getExistingToolFormerBubbleId(id) {
      return bubbles.has(id) ? "bubble-" + id : void 0;
    },
    getOrCreateToolFormerBubbleId(_ctx, data) {
      const id = data.toolCallId;
      if (!bubbles.has(id)) {
        bubbles.set(id, { data, createdAt: Date.now() });
        this._events.push({ t: Date.now(), kind: "create", id });
      }
      return "bubble-" + id;
    },
    upsertToolFormerBubbleData(_bubbleId, data) {
      const id = data.toolCallId;
      if (bubbles.has(id)) {
        bubbles.get(id).data = data;
        this._events.push({ t: Date.now(), kind: "upsert", id, status: data.status });
      }
    },
  };
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ok = (cond, name, detail = "") => {
  console.log(`${cond ? "[ok]" : "[FAIL]"} ${name}${detail ? " " + detail : ""}`);
  if (!cond) process.exitCode = 1;
};

async function main() {
  // ---- S1: 并行爆发 3 个 callId，1s 错峰 ----
  {
    const a = makeAdapter();
    const t0 = Date.now();
    __cdStaggerReveal(a, {}, { toolCallId: "c1", status: "running" });
    await sleep(60);
    __cdStaggerReveal(a, {}, { toolCallId: "c2", status: "running" });
    await sleep(60);
    __cdStaggerReveal(a, {}, { toolCallId: "c3", status: "running" });
    await sleep(300);
    const nEarly = a._bubbles.size;
    await sleep(1800);
    const created = a._events
      .filter((e) => e.kind === "create")
      .map((e) => e.t - t0);
    ok(nEarly === 1, "S1 第一张立即出现（t≈0），其余未出现", `early=${nEarly}`);
    ok(
      a._bubbles.size === 3,
      "S1 最终 3 张全部出现",
      `gaps=${created.map((t) => Math.round(t / 100) * 100).join(",")}`,
    );
    const gaps = created.slice(1).map((t, i) => t - created[i]);
    ok(
      gaps.every((g) => g > 800 && g < 1300),
      "S1 相邻出场间隔 ≈1000ms",
      `gaps=${gaps.map((g) => Math.round(g)).join(",")}`,
    );
  }

  // ---- S2: 快速完成（completed 在 reveal 前到达）→ reveal 时用完成态 ----
  {
    const a = makeAdapter();
    __cdStaggerReveal(a, {}, { toolCallId: "f1", status: "running" });
    await sleep(50);
    __cdStaggerReveal(a, {}, { toolCallId: "f1", status: "running", step: 2 });
    await sleep(50);
    __cdStaggerReveal(a, {}, { toolCallId: "f1", status: "completed", result: "ok" });
    await sleep(1300);
    const b = a._bubbles.get("f1");
    ok(
      b && b.data.status === "completed" && b.data.result === "ok",
      "S2 reveal 时用最新（完成态）数据",
      JSON.stringify(b?.data),
    );
    ok(
      a._events.filter((e) => e.kind === "create").length === 1,
      "S2 只建卡一次",
    );
  }

  // ---- S3: reveal 后的事件即时 upsert ----
  {
    const a = makeAdapter();
    __cdStaggerReveal(a, {}, { toolCallId: "s3", status: "running" });
    await sleep(1100);
    const t0 = Date.now();
    __cdStaggerReveal(a, {}, { toolCallId: "s3", status: "completed", result: "x" });
    const upserts = a._events.filter((e) => e.kind === "upsert" && e.t >= t0);
    ok(
      upserts.length === 1 && upserts[0].status === "completed",
      "S3 已出场 callId 事件即时 upsert（不延迟）",
    );
  }

  // ---- S4: 串行到达（间隔 >1s）不干预，各自立即出现 ----
  {
    const a = makeAdapter();
    const t0 = Date.now();
    __cdStaggerReveal(a, {}, { toolCallId: "q1", status: "running" });
    await sleep(1200);
    __cdStaggerReveal(a, {}, { toolCallId: "q2", status: "running" });
    await sleep(300);
    const created = a._events
      .filter((e) => e.kind === "create")
      .map((e) => Math.round((e.t - t0) / 100) * 100);
    ok(
      created.length === 2 && created[0] < 200 && created[1] >= 1100 && created[1] < 1600,
      "S4 串行到达各自立即出现（间隔未被拉伸）",
      `created=${created.join(",")}`,
    );
  }

  // ---- S5: disposed 后 timer 不建卡 ----
  {
    const a = makeAdapter();
    __cdStaggerReveal(a, {}, { toolCallId: "d1", status: "running" });
    a.disposed = true;
    await sleep(1300);
    ok(
      !a._bubbles.has("d1"),
      "S5 disposed 后 reveal timer 不建卡",
    );
  }

  // ---- S6: 无 toolCallId 数据兜底立即建卡 ----
  {
    const a = makeAdapter();
    __cdStaggerReveal(a, {}, { status: "running" });
    ok(a._bubbles.size === 1, "S6 无 callId 时立即建卡（回退现状）");
  }

  console.log(process.exitCode ? "==> FAIL" : "==> ALL PASS");
}

main();
