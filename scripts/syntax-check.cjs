#!/usr/bin/env node
// 可靠的 bundle 语法检查（node --check 对 40MB 级 minified bundle 只校验前 ~14KB，
// 深层注入的错误检测不到——用 vm 全量解析替代）
// 用法: node scripts/syntax-check.cjs <file> <esm|cjs>
//   esm -> vm.SourceTextModule（workbench，需 --experimental-vm-modules）
//   cjs -> vm.Script（out/main.js、cursor-agent-exec/dist/main.js）
const vm = require("vm");
const fs = require("fs");

const file = process.argv[2];
const mode = process.argv[3] || "cjs";
if (!file) {
  console.error("usage: syntax-check.cjs <file> <esm|cjs>");
  process.exit(2);
}
const src = fs.readFileSync(file, "utf8");
try {
  if (mode === "esm") {
    new vm.SourceTextModule(src, { identifier: file });
  } else {
    new vm.Script(src, { filename: file });
  }
  console.log(`[syntax-check] ${mode} OK  ${file}`);
} catch (e) {
  console.error(`[syntax-check] ${mode} FAIL ${file}: ${e.message}`);
  process.exit(1);
}
