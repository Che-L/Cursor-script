// Seed default config + enable + sync, then verify direct model registration.
const http = require('http');
function getJson(url){return new Promise((res,rej)=>{http.get(url,r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>res(JSON.parse(d)));}).on('error',rej);});}
(async()=>{
  const targets = await getJson('http://127.0.0.1:9223/json');
  const page = targets.find(t=>t.type==='page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id=0; const pend={};
  const send=(m,p)=>{const i=++id; return new Promise((res,rej)=>{pend[i]={res,rej}; ws.send(JSON.stringify({id:i,method:m,params:p}));});};
  ws.onmessage=e=>{const m=JSON.parse(e.data); if(m.id&&pend[m.id]){pend[m.id].res(m.result); delete pend[m.id];}};
  await new Promise(r=>ws.onopen=r);
  await send('Runtime.enable');
  const evl=async e=>{const r=await send('Runtime.evaluate',{expression:e,returnByValue:true,awaitPromise:true});return r.result && r.result.value;};
  const DEFAULT = JSON.stringify({
    providers:[{id:"p1",endpoint:"https://opencode.ai/zen/go/v1",key:"key1"}],
    models:[
      {name:"DeepSeek V4 Flash",id:"deepseek-v4-flash",provider:"p1",contextWindow:272000,thinkingLevels:["low","high","max"],defaultReasoning:"high",textOnly:true},
      {name:"MIMO 2.5",id:"mimo-v2.5",provider:"p1",contextWindow:272000,thinkingLevels:["low","medium","high"]}
    ],
    defaultModel:"DeepSeek V4 Flash",
    defaultVisionModel:"MIMO 2.5"
  });
  const esc = JSON.stringify(DEFAULT);
  console.log('seed:', await evl(`(function(){try{localStorage.setItem("cd-direct-config",${esc});localStorage.setItem("cd-direct-enabled","1");if(window.__cdSyncModels)window.__cdSyncModels();return "ok"}catch(e){return "err:"+e.message}})()`));
  await new Promise(r=>setTimeout(r,1200));
  console.log('__cdContextWindows:', await evl('JSON.stringify(window.__cdContextWindows)'));
  console.log('__cd2Cfg models:', await evl(`(function(){var c=window.__cd2Cfg?window.__cd2Cfg():null;return c?c.models.map(function(m){return m.name}).join(","):"null"})()`));
  ws.close(); process.exit(0);
})().catch(e=>{console.error('ERR', e.message); process.exit(1);});
