#!/usr/bin/env python3
"""safeStorage 明文包装（debug 模式）: 拦截主进程 safeStorage 的加解密，
改为明文直存，彻底绕过 macOS 钥匙串（消除每次启动的钥匙串授权弹窗）。
用法: python3 patch-03-safe-storage.py <out/main.js> <backup_dir>
幂等: 以 [CD-SAFE] 为标记
"""
import sys, os, shutil

PATH = sys.argv[1]
BACKUP = sys.argv[2]
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

# main.js 是 ES Module（package.json "type": "module"），没有全局 require。
# 必须用 ESM 顶层 await import('electron')，且要写在模块顶层（不包 IIFE），
# 这样在模块其余代码运行前就完成包装，不存在竞态。
OLD_WRAPPER = r'''(function(){
try{
  var e=require('electron');
  var ss=e.safeStorage;
  if(ss&&!ss.__CD_WRAPPED){
    ss.__CD_WRAPPED=true;
    ss.encryptString=function(s){
      return Buffer.from('CDPT:'+String(s),'utf8');
    };
    ss.decryptString=function(b){
      var t=Buffer.isBuffer(b)?b.toString('utf8'):String(b);
      if(t.indexOf('CDPT:')===0)return t.slice(5);
      throw new Error('CD: legacy keychain secret (re-login required)');
    };
    ss.isEncryptionAvailable=function(){return true;};
    console.log('[CD-SAFE] safeStorage wrapped: plaintext debug mode');
  }
}catch(err){
  console.log('[CD-SAFE] wrap failed:', err&&err.message);
}
})();'''

WRAPPER = r'''try{
  var __cdSafeMod=await import('electron');
  var __cdSafeSS=__cdSafeMod.safeStorage;
  if(__cdSafeSS&&!__cdSafeSS.__CD_WRAPPED){
    __cdSafeSS.__CD_WRAPPED=true;
    __cdSafeSS.encryptString=function(s){
      return Buffer.from('CDPT:'+String(s),'utf8');
    };
    __cdSafeSS.decryptString=function(b){
      var t=Buffer.isBuffer(b)?b.toString('utf8'):String(b);
      if(t.indexOf('CDPT:')===0)return t.slice(5);
      throw new Error('CD: legacy keychain secret (re-login required)');
    };
    __cdSafeSS.isEncryptionAvailable=function(){return true;};
    console.log('[CD-SAFE] safeStorage wrapped: plaintext debug mode');
  }
}catch(err){
  console.log('[CD-SAFE] wrap failed:', err&&err.message);
}'''

if "[CD-SAFE]" in src:
    if OLD_WRAPPER in src:
        src = src.replace(OLD_WRAPPER, WRAPPER, 1)
        shutil.copy2(PATH, os.path.join(BACKUP, "main.js.pre-safe"))
        with open(PATH, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(src)
        print("  [ok] 已把旧 CJS 包装替换为 ESM 顶层 await 版")
    else:
        print("  [skip] safeStorage 包装已存在（ESM 版）")
else:
    src = WRAPPER + src
    shutil.copy2(PATH, os.path.join(BACKUP, "main.js.pre-safe"))
    with open(PATH, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print("  [ok] 已注入 safeStorage 明文包装")
