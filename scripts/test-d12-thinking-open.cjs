#!/usr/bin/env node
/**
 * Direct2 patch-d12 逻辑单测（v2）：从当前 workbench bundle 提取 [CD2-THINKGROUP-AUTOOPEN]
 * 注入的 Te.isOpen 表达式，mock re/Q/G/o 四闭包 + 行对象，验证 10 个场景。
 *
 * v2 关键变化（2026-08-11）：
 *   - 流式信号从 Q()（气泡加载集合，流式时恒 false）改为
 *     Ke.isStreaming===!0 || o()（组流式 || 整轮生成中）；
 *   - items 结构从 `entry.step` 改为直接 `.step`（Xvm 组内是原始 activity，
 *     与库里 hBc 的判断一致）。
 *
 * 用法: node scripts/test-d12-thinking-open.cjs
 * 通过标准: 全部断言通过 exit 0；任一失败打印 FAIL 并 exit 1。
 */
const fs = require("fs");
const path = require("path");

const WB = path.join(
  process.env.HOME,
  "Applications/CursorDirect2.app/Contents/Resources/app/out/vs/workbench/workbench.desktop.main.js",
);
const src = fs.readFileSync(WB, "utf8");
const MARK = "/*[CD2-THINKGROUP-AUTOOPEN]*/Te={isOpen:Ke=>";
const TAIL = ",isLoading:Ke=>Q().has(Ke.rowId),onOpenChange:";
const i0 = src.indexOf(MARK);
const i1 = src.indexOf(TAIL, i0);
if (i0 < 0 || i1 < 0) {
  console.error("FAIL: [CD2-THINKGROUP-AUTOOPEN] expression not found in bundle");
  process.exit(1);
}
const m = { 1: src.slice(i0 + MARK.length, i1) };
const isOpenExpr = m[1];
console.log("[ok] extracted isOpen expression (%d chars)", isOpenExpr.length);

// 用闭包变量构造 isOpen 函数（v2 表达式额外引用 o）
function makeIsOpen({ re, Q, G, o }) {
  return new Function("re", "Q", "G", "o", "return (Ke) => " + isOpenExpr)(re, Q, G, o);
}

// 行对象工厂：v2 组行带 isStreaming；items 为原始 activity（直接 .step）
const thinkGroup = (streaming) => ({
  kind: "activityGroup",
  rowId: "r-think",
  isStreaming: streaming,
  items: [{ kind: "activity", id: "t:1", step: { type: "thinking", status: streaming ? "generating" : "none" } }],
});
const toolGroup = {
  kind: "activityGroup",
  rowId: "r-tool",
  isStreaming: true,
  items: [{ kind: "activity", id: "t:2", step: { type: "tool-call", status: "generating" } }],
};
const otherRow = { kind: "assistantMarkdown", rowId: "r-md" };

let failures = 0;
const ok = (cond, name, detail = "") => {
  console.log(`${cond ? "[ok]" : "[FAIL]"} ${name}${detail ? " " + detail : ""}`);
  if (!cond) failures++;
};

// E2: CDt workGroup/notification 递归必须补传 activityGroupControl（否则内嵌行的
// isOpen 永不调用，E1 不生效——v2 实测不展开的根因）
{
  const REC = "h=S=>XE(CDt,{activityStepGap:i,insetRow:!1,row:S,/*[CD2-CTRL-PROPAGATE]*/activityGroupControl:r,workGroupControl:s,notificationControl:o})";
  const n = src.split(REC).length - 1;
  const marker = src.includes("[CD2-CTRL-PROPAGATE]");
  const okE2 = n === 2 && marker;
  console.log(`${okE2 ? "[ok]" : "[FAIL]"} E2 递归 CDt 补传 activityGroupControl x${n} ${marker ? "(标记在)" : "(标记缺!)"}`);
  if (!okE2) failures++;
}

const noUser = () => new Map();
const userClosed = () => new Map([["r-think", false]]);
const userOpen = () => new Map([["r-think", true]]);

// S1: thinking 组流式中（isStreaming=true）+ 用户未操作 → 自动展开
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => false });
  ok(fn(thinkGroup(true)) === true, "S1 thinking组流式中(isStreaming) → 展开");
}
// S2: thinking 组流式中（isStreaming=true）+ o()=true → 展开
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => true });
  ok(fn(thinkGroup(true)) === true, "S2 thinking组流式中 + 整轮生成中 → 展开");
}
// S3: thinking 组已不流式但整轮仍在生成（think 结束、正文流式）→ 保持展开不闪断
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => true });
  ok(fn(thinkGroup(false)) === true, "S3 thinking结束但轮次生成中 → 保持展开");
}
// S4: thinking 组非流式 + 轮次结束 → 回落 re（默认收起）
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => false });
  ok(fn(thinkGroup(false)) === false, "S4 thinking结束+轮次结束 → 回落收起");
}
// S5: 用户手动收起过（G 有条目）+ 组流式中 → 尊重用户，不强制展开
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: userClosed, o: () => true });
  ok(fn(thinkGroup(true)) === false, "S5 用户手动收起过 → 不强制展开");
}
// S6: 用户手动展开过（G 有条目, re=true）→ 保持展开
{
  const fn = makeIsOpen({ re: () => true, Q: () => new Set(), G: userOpen, o: () => false });
  ok(fn(thinkGroup(false)) === true, "S6 用户手动展开过 → 保持展开");
}
// S7: 纯工具组流式中 → 不展开（行为不变）
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => true });
  ok(fn(toolGroup) === false, "S7 纯工具组流式中 → 不展开");
}
// S8: 非 activityGroup 行 → 不展开
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => true });
  ok(fn(otherRow) === false, "S8 非 activityGroup 行 → 不展开");
}
// S9: 无 items 的组 → false 不崩溃
{
  const fn = makeIsOpen({ re: () => false, Q: () => new Set(), G: noUser, o: () => true });
  ok(fn({ kind: "activityGroup", rowId: "x", isStreaming: true }) === false, "S9 无 items 的组 → false 不崩溃");
}
// S10: re=true 时非流式也保持展开（用户行为不回归）
{
  const fn = makeIsOpen({ re: () => true, Q: () => new Set(), G: noUser, o: () => false });
  ok(fn(thinkGroup(false)) === true, "S10 用户展开态非流式 → 保持展开");
}

// ---- E3: virtual plane 的 Pe.isOpen（主修复，v4）----
// 提取表达式：Pe=pIe(()=>({isOpen:Ye=> <expr> ,isLoading:Ye=>wt.has(...)
{
  const P0 = "Pe=pIe(()=>({isOpen:Ye=>";
  const P1 = ",isLoading:Ye=>wt.has(Ye.rowId)";
  const p0 = src.indexOf(P0);
  const p1 = src.indexOf(P1, p0);
  if (p0 < 0 || p1 < 0 || !src.includes("[CD2-PE-ISOPEN]")) {
    console.log("[FAIL] E3 Pe.isOpen 表达式未找到或标记缺失");
    failures++;
  } else {
    const peExpr = src.slice(p0 + P0.length, p1);
    console.log("[ok] extracted Pe.isOpen expression (%d chars)", peExpr.length);
    const peFn = new Function("t", "return (Ye) => " + peExpr)({ isRowExpanded: () => false });
    // P1: thinking 组流式中(isStreaming=true) → 展开
    ok(peFn(thinkGroup(true)) === true, "P1 Pe: thinking组流式中 → 展开");
    // P2: thinking 组结束(isStreaming=false) → 回落收起
    ok(peFn(thinkGroup(false)) === false, "P2 Pe: thinking结束 → 回落收起");
    // P3: 用户展开过（t.isRowExpanded=true）→ 保持展开
    const peFn2 = new Function("t", "return (Ye) => " + peExpr)({ isRowExpanded: () => true });
    ok(peFn2(thinkGroup(false)) === true, "P3 Pe: 用户展开过 → 保持展开");
    // P4: 纯工具组流式中 → 不展开
    ok(peFn(toolGroup) === false, "P4 Pe: 纯工具组流式中 → 不展开");
    // P5: 非 activityGroup 行 → 不展开
    ok(peFn(otherRow) === false, "P5 Pe: 非 activityGroup 行 → 不展开");
  }
}

console.log(failures ? "==> FAIL" : "==> ALL PASS");
process.exit(failures ? 1 : 0);
