#!/usr/bin/env node
/* 行为单测：从已打补丁的扩展 bundle 提取 d7b/d7g/d7h 注入，直接执行验证。
   用例覆盖：① text+image_url → 剥图留文本；② 纯图消息 → 补文本占位（不空）；
   ③ 工具返回 JSON 内嵌 image → 剥；④ 无标记 → 完全不动；⑤ 处理后标记移除；
   ⑥ responses(input) 格式 → 剥；⑦ 工具 JSON 内嵌 image_url → 剥；
   ⑧ 会话记忆：带标记请求后，同模型无标记的工具轮请求也剥；
   ⑨ 他模型不受记忆影响；⑩ <image_files> 块 → 记忆记录图片路径；
   ⑪ 新对话无图 → 清除记忆路径；⑫ vision 参数记录进记忆；
   ⑬ 路径刷新保留 vision；
   ⑭ d7g：仅 vision 子代理（_==="vision"）换模型+注路径；explore/general 不碰；
   ⑮ d7i：内置 agents 目录 unshift 到 computeAgentsDirs 最前（最高优先级），
      扩展 agents/vision.md 随构建分发。 */
const fs = require('fs');
const path = require('path');

const BUNDLE = process.argv[2] || path.join(process.env.HOME,
  'Applications/CursorDirect2.app/Contents/Resources/app/extensions/cursor-agent-exec/dist/main.js');
const src = fs.readFileSync(BUNDLE, 'utf-8');

const start = src.indexOf('/*[CD2-EXTIMG]*/');
if (start < 0) { console.error('FAIL: [CD2-EXTIMG] marker not found'); process.exit(1); }
// IIFE 从 (function(){ 到 )})(); 
const iifeStart = src.indexOf('(function(){', start);
const iifeEnd = src.indexOf('})();', iifeStart);
const iife = src.slice(iifeStart, iifeEnd + 5);

let pass = 0, fail = 0;
function resetMem() { try { delete globalThis.__cdTextOnlyModels; } catch (e) {} }
function run(name, body, n, expect) {
  const e = JSON.parse(JSON.stringify(body));
  const ncopy = n ? n.map(x => ({ ...x })) : null;
  // 执行 IIFE：它引用自由变量 e、n
  const fn = new Function('e', 'n', iife);
  fn(e, ncopy);
  const ok = expect(e, ncopy);
  if (ok) { pass++; console.log('  [ok] ' + name); }
  else { fail++; console.error('  [FAIL] ' + name + '\n    e=' + JSON.stringify(e).slice(0, 300) + '\n    n=' + JSON.stringify(ncopy)); }
}

console.log('== d7b behavior tests ==');

// ① text + image_url
run('strip image part, keep text', {
  model: 'm', messages: [{ role: 'user', content: [
    { type: 'text', text: 'hello' },
    { type: 'image_url', image_url: { url: 'data:image/png;base64,AAA' } },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }], (e) => {
  const c = e.messages[0].content;
  return c.length === 1 && c[0].type === 'text' && c[0].text === 'hello';
});

// ② image-only message -> placeholder text (not empty)
run('image-only message gets text placeholder', {
  model: 'm', messages: [{ role: 'user', content: [
    { type: 'image_url', image_url: { url: 'data:image/png;base64,BBB' } },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }], (e) => {
  const c = e.messages[0].content;
  return Array.isArray(c) && c.length === 1 && c[0].type === 'text' &&
    c[0].text.indexOf('[image omitted') >= 0;
});

// ③ tool JSON content with embedded image -> stripped
run('tool result JSON embedded image stripped', {
  model: 'm', messages: [{
    role: 'tool', tool_call_id: 't1', content: JSON.stringify({
      content: [{ type: 'image', image: 'aGVsbG8=' }, { type: 'text', text: 'keep' }],
      other: 1,
    }),
  }],
}, [{ id: '__cd_text_only', value: '1' }], (e) => {
  const parsed = JSON.parse(e.messages[0].content);
  return parsed.content.length === 1 && parsed.content[0].text === 'keep' && parsed.other === 1;
});

// ④ no marker, model never seen -> untouched
resetMem();
run('no marker -> untouched', {
  model: 'm', messages: [{ role: 'user', content: [
    { type: 'image_url', image_url: { url: 'data:image/png;base64,CCC' } },
  ] }],
}, [], (e) => {
  return e.messages[0].content.length === 1 && e.messages[0].content[0].type === 'image_url';
});

// ⑤ marker removed after processing
run('marker removed after processing', {
  model: 'm', messages: [{ role: 'user', content: [{ type: 'text', text: 'x' }] }],
}, [{ id: '__cd_text_only', value: '1' }, { id: 'reasoning', value: 'high' }], (e, n) => {
  return n.length === 1 && n[0].id === 'reasoning';
});

// ⑥ input-format (responses) stripped too
run('responses format (input) stripped', {
  model: 'm', input: [{ role: 'user', content: [
    { type: 'input_image', image_url: 'data:image/png;base64,DDD' },
    { type: 'input_text', text: 'hi' },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }], (e) => {
  const c = e.input[0].content;
  return c.length === 1 && c[0].type === 'input_text';
});

// ⑦ tool result JSON with image_url item stripped
run('tool result JSON embedded image_url stripped', {
  model: 'm', messages: [{
    role: 'tool', tool_call_id: 't2', content: JSON.stringify({
      content: [{ type: 'image_url', image_url: { url: 'data:image/png;base64,EEE' } }, { type: 'text', text: 'keep2' }],
      other: 2,
    }),
  }],
}, [{ id: '__cd_text_only', value: '1' }], (e) => {
  const parsed = JSON.parse(e.messages[0].content);
  return parsed.content.length === 1 && parsed.content[0].text === 'keep2' && parsed.other === 2;
});

// ⑧ session memory: marked request records model id; later tool-round request
//    (empty params, same model) is stripped too — fixes re-serialized user image.
resetMem();
run('marked request records textOnly model in session memory', {
  model: 'deepseek-v4-flash', messages: [{ role: 'user', content: [
    { type: 'image_url', image_url: { url: 'data:image/png;base64,FFF' } },
    { type: 'text', text: 'first' },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }, { id: 'reasoning', value: 'high' }], (e, n) => {
  const c = e.messages[0].content;
  return c.length === 1 && c[0].text === 'first' && n.length === 1 && n[0].id === 'reasoning';
});
run('tool-round request (no marker, same model) stripped via memory', {
  model: 'deepseek-v4-flash', messages: [
    { role: 'user', content: [{ type: 'text', text: 'sys' }] },
    { role: 'assistant', content: '', tool_calls: [{ id: 'c1' }] },
    { role: 'tool', tool_call_id: 'c1', content: 'ok' },
  ].concat([{ role: 'user', content: [
    { type: 'text', text: 'before' },
    { type: 'image_url', image_url: { url: 'data:image/png;base64,GGG' } },
    { type: 'text', text: 'after' },
  ] }]),
}, [], (e) => {
  // 4th message: image stripped
  return e.messages[3].content.length === 2 && e.messages[3].content[0].text === 'before' &&
    e.messages[3].content[1].text === 'after';
});
// ⑨ memory does not affect a different (vision) model
run('other model not stripped via memory', {
  model: 'mimo-v2-omni', messages: [{ role: 'user', content: [
    { type: 'image_url', image_url: { url: 'data:image/png;base64,HHH' } },
  ] }],
}, [], (e) => {
  return e.messages[0].content.length === 1 && e.messages[0].content[0].type === 'image_url';
});

// ⑩ request with <image_files> block records paths in session memory
resetMem();
run('image_files block records paths in memory', {
  model: 'deepseek-v4-flash', messages: [{ role: 'user', content: [
    { type: 'text', text: '<image_files>\nThe following images were provided by the user and saved to the workspace for future use:\n1. /tmp/a.png\n2. /tmp/b.png\n\nThese images can be copied for use in other locations.\n</image_files>' },
    { type: 'text', text: 'analyze' },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }], () => {
  const rec = globalThis.__cdTextOnlyModels && globalThis.__cdTextOnlyModels['deepseek-v4-flash'];
  return !!rec && Array.isArray(rec.paths) && rec.paths.length === 2 &&
    rec.paths[0] === '/tmp/a.png' && rec.paths[1] === '/tmp/b.png';
});

// ⑪ fresh text-only request WITHOUT image_files block clears recorded paths
run('fresh no-image request clears recorded paths', {
  model: 'deepseek-v4-flash', messages: [{ role: 'user', content: [
    { type: 'text', text: 'hello, no image this time' },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }], () => {
  const rec = globalThis.__cdTextOnlyModels && globalThis.__cdTextOnlyModels['deepseek-v4-flash'];
  return !!rec && !!rec.ts && rec.paths === void 0;
});

// ⑫ marked request with __cd_vision_model param records vision in memory
resetMem();
run('vision param records vision model in memory', {
  model: 'deepseek-v4-flash', messages: [{ role: 'user', content: [
    { type: 'text', text: 'x' },
  ] }],
}, [{ id: '__cd_text_only', value: '1' }, { id: '__cd_vision_model', value: 'mimo-v2.5' }], (e, n) => {
  const rec = globalThis.__cdTextOnlyModels && globalThis.__cdTextOnlyModels['deepseek-v4-flash'];
  return !!rec && rec.vision === 'mimo-v2.5' && n.length === 0;
});

// ⑬ later tool-round request with <image_files> block refreshes paths, keeps vision
run('paths refresh preserves vision in memory', {
  model: 'deepseek-v4-flash', messages: [{ role: 'user', content: [
    { type: 'text', text: '<image_files>\nThe following images were provided by the user and saved to the workspace for future use:\n1. /tmp/c.png\n\nThese images can be copied for use in other locations.\n</image_files>' },
  ] }],
}, [], () => {
  const rec = globalThis.__cdTextOnlyModels && globalThis.__cdTextOnlyModels['deepseek-v4-flash'];
  return !!rec && rec.vision === 'mimo-v2.5' && Array.isArray(rec.paths) &&
    rec.paths.length === 1 && rec.paths[0] === '/tmp/c.png';
});

// ⑭ d7g vision 子代理模型绑定（i5 返回处 IIFE）：仅当子代理类型 _==="vision"
//    且父模型（textOnly）记忆命中（fresh + paths + vision）时，resolvedModelId
//    覆盖为 vision 模型并在 n.prompt 追加 <image_files> 路径块。
//    关键边界：explore 等其他子代理一律不换模型、不注路径（不拦截）。
const vStart = src.indexOf('/*[CD2-SUBVISION]*/resolvedModelId:');
if (vStart < 0) { console.error('FAIL: [CD2-SUBVISION] marker not found in bundle'); process.exit(1); }
const exprStart = vStart + '/*[CD2-SUBVISION]*/resolvedModelId:'.length;
const exprEnd = src.indexOf(',subagentIdToResume:h', exprStart);
if (exprEnd < 0) { console.error('FAIL: d7g expression end not found'); process.exit(1); }
const expr = src.slice(exprStart, exprEnd); // (function(){...})()
function runI5(typeName, C, rawArgs, parentInfo) {
  const fn = new Function('_', 'C', 'n', 'i', 'return ' + expr + ';');
  return fn(typeName, C, rawArgs, parentInfo);
}
function mem(parent, over) {
  const o = { ts: Date.now(), paths: ['/tmp/a.png', '/tmp/b.png'], vision: 'mimo-v2.5' };
  Object.assign(o, over || {});
  return { [parent]: o };
}

resetMem();
{
  // vision 类型 + 父 textOnly 记忆命中 → 模型覆盖 + prompt 追加路径块
  globalThis.__cdTextOnlyModels = mem('deepseek-v4-flash');
  const ra = { prompt: 'view the image' };
  const out = runI5('vision', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/mimo-v2.5' &&
    typeof ra.prompt === 'string' && ra.prompt.indexOf('<image_files>') >= 0 &&
    ra.prompt.indexOf('1. /tmp/a.png') >= 0 && ra.prompt.indexOf('2. /tmp/b.png') >= 0;
  if (ok) { pass++; console.log('  [ok] vision subagent -> model overridden + paths block appended'); }
  else { fail++; console.error('  [FAIL] vision subagent override: out=' + out + ' prompt=' + JSON.stringify(ra.prompt)); }
}
resetMem();
{
  // KEY: explore 类型 + 同样记忆 → 不换模型、不注路径
  globalThis.__cdTextOnlyModels = mem('deepseek-v4-flash');
  const ra = { prompt: 'explore the codebase' };
  const out = runI5('explore', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/deepseek-v4-flash' && ra.prompt === 'explore the codebase';
  if (ok) { pass++; console.log('  [ok] explore subagent untouched (no interception)'); }
  else { fail++; console.error('  [FAIL] explore must not be intercepted: out=' + out + ' prompt=' + JSON.stringify(ra.prompt)); }
}
resetMem();
{
  // generalPurpose（默认类型）同样不碰
  globalThis.__cdTextOnlyModels = mem('deepseek-v4-flash');
  const ra = { prompt: 'general task' };
  const out = runI5('generalPurpose', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/deepseek-v4-flash' && ra.prompt === 'general task';
  if (ok) { pass++; console.log('  [ok] generalPurpose subagent untouched'); }
  else { fail++; console.error('  [FAIL] generalPurpose must not be intercepted: out=' + out); }
}
resetMem();
{
  // vision 类型但无记忆（无图对话）→ 不动
  const ra = { prompt: 'view' };
  const out = runI5('vision', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/deepseek-v4-flash' && ra.prompt === 'view';
  if (ok) { pass++; console.log('  [ok] vision subagent no memory -> untouched'); }
  else { fail++; console.error('  [FAIL] vision no memory: out=' + out); }
}
resetMem();
{
  // vision + 记忆过期 → 不动
  globalThis.__cdTextOnlyModels = { 'deepseek-v4-flash': { ts: Date.now() - 7200000, paths: ['/old.png'], vision: 'mimo-v2.5' } };
  const ra = { prompt: 'view' };
  const out = runI5('vision', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/deepseek-v4-flash' && ra.prompt === 'view';
  if (ok) { pass++; console.log('  [ok] vision expired memory -> untouched'); }
  else { fail++; console.error('  [FAIL] vision expired: out=' + out); }
}
resetMem();
{
  // vision + 记忆无 vision 字段（未配置 defaultVisionModel）→ 不覆盖模型
  globalThis.__cdTextOnlyModels = mem('deepseek-v4-flash', { vision: void 0 });
  const ra = { prompt: 'view' };
  const out = runI5('vision', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/deepseek-v4-flash';
  if (ok) { pass++; console.log('  [ok] vision no vision field -> model untouched'); }
  else { fail++; console.error('  [FAIL] vision no vision field: out=' + out); }
}
resetMem();
{
  // vision + 裸 id（无 direct/ 前缀）→ 覆盖为裸 vision id
  globalThis.__cdTextOnlyModels = mem('deepseek-v4-flash');
  const ra = { prompt: 'view' };
  const out = runI5('vision', 'deepseek-v4-flash', ra, { modelName: 'deepseek-v4-flash' });
  const ok = out === 'mimo-v2.5';
  if (ok) { pass++; console.log('  [ok] vision bare id -> bare vision model'); }
  else { fail++; console.error('  [FAIL] vision bare id: out=' + out); }
}
resetMem();
{
  // prompt 已含 <image_files> → 不重复追加，模型仍覆盖
  globalThis.__cdTextOnlyModels = mem('deepseek-v4-flash');
  const ra = { prompt: 'view <image_files>\n1. /tmp/z.png\n</image_files>' };
  const out = runI5('vision', 'direct/deepseek-v4-flash', ra, { modelName: 'direct/deepseek-v4-flash' });
  const ok = out === 'direct/mimo-v2.5' && ra.prompt.indexOf('1. /tmp/a.png') < 0;
  if (ok) { pass++; console.log('  [ok] vision prompt already has block -> no duplicate'); }
  else { fail++; console.error('  [FAIL] vision duplicate block: out=' + out); }
}
resetMem();

// ⑮ 内置子代理目录（patch-d7i）：bundle 里 computeAgentsDirs 已 unshift 内置目录
//    （最高优先级：内置 > 项目 > 用户 > 插件），且扩展 agents 目录里有 vision.md
{
  const noD7h = src.indexOf('/*[CD2-VISION]*/') < 0;
  const noProbe = src.indexOf('CD2-PROBE') < 0;
  const hasD7g = src.indexOf('/*[CD2-SUBVISION]*/') >= 0;
  const hasD7e = src.indexOf('/*[CD2-SUBIMG]*/') >= 0;
  const d7i = src.indexOf('/*[CD2-BUILTIN-AGENTS]*/');
  const d7iOk = d7i >= 0 &&
    src.indexOf('t.unshift({dirPath:(0,o.join)(__dirname,"..","agents"),source:"builtin"});', d7i) >= 0;
  // 优先级：unshift 必须位于该函数里 workspace 目录条目之后、getThirdParty 之前
  const d7iOrder = d7i >= 0 &&
    src.indexOf('dirPath:(0,o.join)(e,".cursor","agents")', d7i) < 0 &&
    src.indexOf('dirPath:(0,o.join)(e,".cursor","agents")') < d7i;
  if (noD7h && noProbe && hasD7g && !hasD7e && d7iOk && d7iOrder) {
    pass++; console.log('  [ok] bundle: no d7h/probe, d7g present, d7e removed, d7i builtin dir prepended (highest priority)');
  } else {
    fail++; console.error('  [FAIL] bundle state: noD7h=' + noD7h + ' noProbe=' + noProbe + ' hasD7g=' + hasD7g +
      ' hasD7e=' + hasD7e + ' d7iOk=' + d7iOk + ' d7iOrder=' + d7iOrder);
  }
  // 内置 agents 文件：<扩展根>/agents/vision.md 必须存在且 frontmatter 合法
  const agentsFile = path.join(path.dirname(BUNDLE), '..', 'agents', 'vision.md');
  if (fs.existsSync(agentsFile)) {
    const txt = fs.readFileSync(agentsFile, 'utf-8');
    const m = txt.match(/^---\s*\n([\s\S]*?)\n---\s*\n?([\s\S]*)$/m);
    let ok = false;
    if (m) {
      const fm = {};
      for (const line of m[1].split('\n')) {
        const t = line.trim();
        if (!t.length || t.startsWith('#')) continue;
        const idx = t.indexOf(':');
        if (idx < 0) continue;
        fm[t.slice(0, idx).trim().toLowerCase()] = t.slice(idx + 1).trim();
      }
      ok = fm.name === 'vision' && (fm['model'] || 'inherit') === 'inherit' &&
        fm.readonly === 'true' && (fm.description || '').indexOf('Image analysis specialist') >= 0 &&
        m[2].trim().length > 50;
    }
    if (ok) { pass++; console.log('  [ok] builtin agent file valid: ' + agentsFile); }
    else { fail++; console.error('  [FAIL] builtin agent file invalid: ' + agentsFile); }
  } else {
    fail++; console.error('  [FAIL] builtin agent file missing: ' + agentsFile);
  }
}
resetMem();

// ⑯ d6 默认配置（workbench）：DEFAULT_CFG.models 只含 deepseek-v4-flash + mimo-v2.5；
//     onSave 对空输入框走"恢复默认配置"（不再报 JSON 解析失败）
{
  const WB = path.join(process.env.HOME,
    'Applications/CursorDirect2.app/Contents/Resources/app/out/vs/workbench/workbench.desktop.main.js');
  const wsrc = fs.readFileSync(WB, 'utf-8');
  const dm = wsrc.match(/var DEFAULT_CFG=\{endpoint:.*?models:\[(.*?)\]};/s);
  let modelsOk = false;
  if (dm) {
    const ids = (dm[1].match(/\{id:"([^"]+)"[^}]*\}/g) || []).map(s => (s.match(/id:"([^"]+)"/) || [])[1]);
    modelsOk = ids.length === 2 && ids.indexOf('deepseek-v4-flash') >= 0 && ids.indexOf('mimo-v2.5') >= 0 &&
      ids.indexOf('deepseek-v4-pro') < 0 && ids.indexOf('mimo-v2.5-pro') < 0 &&
      dm[0].indexOf('textOnly:true') >= 0;
  }
  const noPro = wsrc.indexOf('"deepseek-v4-pro"') < 0 && wsrc.indexOf('"mimo-v2.5-pro"') < 0;
  const emptyResets = wsrc.indexOf('JSON.parse(JSON.stringify(DEFAULT_CFG))') >= 0 &&
    wsrc.indexOf('\\u2713 \\u5df2\\u6062\\u590d\\u9ed8\\u8ba4\\u914d\\u7f6e') >= 0;
  if (modelsOk && noPro && emptyResets) {
    pass++; console.log('  [ok] d6: default config = 2 models (flash+2.5, no -pro), empty-save resets to default');
  } else {
    fail++; console.error('  [FAIL] d6 default config: modelsOk=' + modelsOk + ' noPro=' + noPro + ' emptyResets=' + emptyResets);
  }
}
resetMem();

// ⑰ d4 variants（workbench）：direct 模型按 thinkingLevels 构造 variants
//    （每个档位一个 variant + 默认档位标 isDefaultNonMaxConfig），修复
//    "模型选择器里 Thinking 三档全不勾选"（原 variants:[] → kPm/Dhi 返回空）。
//    同时行为级模拟验证默认档位解析（flash=high / mimo=medium）。
{
  const WB = path.join(process.env.HOME,
    'Applications/CursorDirect2.app/Contents/Resources/app/out/vs/workbench/workbench.desktop.main.js');
  const wsrc = fs.readFileSync(WB, 'utf-8');
  const d4 = wsrc.indexOf('var __variants4=[];');
  const has = d4 >= 0 &&
    wsrc.indexOf('variants:__variants4') >= 0 &&
    wsrc.indexOf('parameterValues:[{id:"reasoning",value:__ev4[__w4].value}]') >= 0 &&
    wsrc.indexOf('isDefaultNonMaxConfig:__ev4[__w4].value===__dft4') >= 0 &&
    wsrc.indexOf('else if(__mlv4&&__mlv4.length)__dft4=__mlv4.indexOf("medium")>=0?"medium":__mlv4[0]') >= 0;
  // 行为模拟：用与 bundle 相同的算法构造 variants
  const LV_MAP = { none: ['none', 'Off'], low: ['low', 'Low'], medium: ['medium', 'Medium'],
    high: ['high', 'High'], xhigh: ['xhigh', 'Extra High'], max: ['max', 'Max'] };
  const cfg = { models: [
    { id: 'deepseek-v4-flash', thinkingLevels: ['low', 'high', 'max'], defaultReasoning: 'high' },
    { id: 'mimo-v2.5', thinkingLevels: ['low', 'medium', 'high'] } ] };
  function build(rid) {
    const md = cfg.models.find(m => m.id === rid);
    const mlv = Array.isArray(md.thinkingLevels) ? md.thinkingLevels : [];
    const ev = [];
    for (const l of mlv) { const mm = LV_MAP[l]; if (mm) ev.push({ value: mm[0], displayName: mm[1] }); }
    let dft = '';
    if (md && md.defaultReasoning) dft = String(md.defaultReasoning);
    else if (mlv && mlv.length) dft = mlv.indexOf('medium') >= 0 ? 'medium' : mlv[0];
    const variants = [];
    if (ev.length) { for (const e of ev) variants.push({ name: 'direct/' + rid + '@' + e.value,
      parameterValues: [{ id: 'reasoning', value: e.value }],
      isMaxMode: false, isDefaultNonMaxConfig: e.value === dft, isDefaultMaxConfig: false }); }
    return { dft, variants };
  }
  const flash = build('deepseek-v4-flash'), mimo = build('mimo-v2.5');
  const behavior = flash.dft === 'high' && flash.variants.length === 3 &&
    flash.variants.find(v => v.isDefaultNonMaxConfig).parameterValues[0].value === 'high' &&
    mimo.dft === 'medium' && mimo.variants.length === 3 &&
    mimo.variants.find(v => v.isDefaultNonMaxConfig).parameterValues[0].value === 'medium' &&
    mimo.variants.every(v => v.parameterValues.length === 1 && v.parameterValues[0].id === 'reasoning');
  if (has && behavior) {
    pass++; console.log('  [ok] d4: variants built per thinkingLevels (flash default=high, mimo default=medium)');
  } else {
    fail++; console.error('  [FAIL] d4 variants: has=' + has + ' behavior=' + behavior +
      ' (flash dft=' + flash.dft + '/' + flash.variants.length + ', mimo dft=' + mimo.dft + '/' + mimo.variants.length + ')');
  }
}
resetMem();

console.log(`\n== result: ${pass} passed, ${fail} failed ==`);
process.exit(fail ? 1 : 0);
