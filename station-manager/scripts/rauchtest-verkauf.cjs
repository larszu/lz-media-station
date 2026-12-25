// Real Electron IPC acceptance for a PRIVATE staged Manager profile only.
'use strict';
const {app,BrowserWindow,shell}=require('electron');
const assert=require('node:assert/strict'), fs=require('node:fs'), http=require('node:http'), os=require('node:os'), path=require('node:path'), Module=require('node:module');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'lz-manager-paid-'));app.setPath('userData',dir);app.setPath('downloads',dir);
const laden=Module._load;Module._load=function(n,...r){if(n==='bonjour-service')return {Bonjour:class{find(){return {stop(){}};}destroy(){}}};return laden.call(this,n,...r);};
let lizenz=null, mutationen=0, releaseCalls=0, opens=0; const gesehen=[]; shell.openExternal=async()=>{opens++;};
const server=http.createServer((req,res)=>{gesehen.push(`${req.method} ${req.url}`);const json=(code,val)=>{res.writeHead(code,{'Content-Type':'application/json'});res.end(JSON.stringify(val));};
 if(req.url==='/api/identity')return json(200,{id:'paid-fixture',name:'Synthetic station',version:'3.3.0',lizenz});
 if(req.url==='/api/status')return json(200,{active:true,state:'near'});
 if(req.url==='/api/scene')return json(200,{});
 if(req.url==='/latest'){releaseCalls++;return json(500,{})}
 if(req.method!=='GET'){mutationen++;req.resume();return json(200,{ok:true});}
 return json(200,{});
});
async function waitFor(fn){for(let i=0;i<200;i++){if(await fn())return;await new Promise(r=>setTimeout(r,50));}throw Error('timeout');}
function done(code){server.closeAllConnections();server.close();fs.rmSync(dir,{recursive:true,force:true});app.exit(code);}
server.listen(0,'127.0.0.1',()=>{
 const port=server.address().port;fs.writeFileSync(path.join(dir,'stations.json'),JSON.stringify([{host:'127.0.0.1',port}]));const fixture=path.join(dir,'video.mp4');fs.writeFileSync(fixture,'synthetic');process.env.LZ_UPDATE_API=`http://127.0.0.1:${port}/latest`;
 require(process.env.LZ_RAUCH_MAIN?path.resolve(process.env.LZ_RAUCH_MAIN):'../main.js');
 app.whenReady().then(async()=>{
  await waitFor(()=>BrowserWindow.getAllWindows().length===1);const w=BrowserWindow.getAllWindows()[0];const js=s=>w.webContents.executeJavaScript(s);await waitFor(async()=>{try{return (await js('window.station.listStations()')).length===1;}catch{return false;}});
  const api=(s)=>js(s);const id='paid-fixture';
  assert.equal((await api(`window.station.api('${id}','status','GET')`)).status,200);
  assert.equal((await api(`window.station.api('${id}','stop','POST')`)).status,402);
  assert.equal((await api(`window.station.pushConfig(['${id}'],{system_name:'Synthetic'})`))[0].status,402);
  assert.equal((await api(`window.station.uploadTo(['${id}'],'videos',[${JSON.stringify(fixture)}])`))[0].status,402);
  assert.equal(await api(`window.station.adminUrl('${id}')`),null);
  await api(`window.station.openAdmin('${id}')`);assert.equal(opens,0);
  assert.equal((await api(`window.station.setOrdnung(['${id}'],{gruppe:'G'})`)).gesperrt.length,1);
  assert.equal(mutationen,0);
  assert.equal((await api('window.station.updatePruefen()')).stand,'fehler');assert.equal(releaseCalls,0);await api('window.station.updateSeite()');assert.equal(opens,0);
  // Fresh station reports now paid, then changes to Free without waiting for cached poll.
  lizenz={verkaufsbuild:true,lizenzpflicht:true,edition:'pro',updates_bis:'2099-12-31',gesperrt:[],bestand:{}};
  assert.equal((await api(`window.station.api('${id}','stop','POST')`)).status,200);assert.equal(mutationen,1);
  assert.equal((await api(`window.station.setOrdnung(['${id}'],{gruppe:'G'})`)).gesperrt.length,0);
  lizenz={verkaufsbuild:true,lizenzpflicht:true,edition:'pro',updates_bis:'2000-01-01',gesperrt:[],bestand:{}};
  assert.equal((await api(`window.station.api('${id}','stop','POST')`)).status,402);
  lizenz={verkaufsbuild:true,lizenzpflicht:true,edition:'free',gesperrt:['verwaltung','gruppen'],bestand:{}};
  assert.equal((await api(`window.station.api('${id}','stop','POST')`)).status,402);assert.equal(mutationen,1);
  assert.equal((await api(`window.station.setOrdnung(['${id}'],{gruppe:''})`)).gesperrt.length,0);
  console.log(`Protected Manager real Electron ${process.versions.electron}: read, deny legacy/expired IPC/upload/admin/group/update, fresh Pro, revoked cached state and cleanup PASS`);
 }).then(()=>done(0),e=>{console.error(e);done(1);});
});
