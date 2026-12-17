// Użycie: node testy/przegladarka.mjs KATALOG STRONA.html DRUGA_STRONA.html (ścieżki bezwzględne; opis w CLAUDE.md)
import {spawn} from 'child_process';import fs from 'fs';
const S=process.argv[2],url='file:///'+process.argv[3],url2='file:///'+process.argv[4];
const ch=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--disable-gpu','--remote-debugging-port=9333','--user-data-dir='+S+'/prof2','about:blank']);
const sl=ms=>new Promise(r=>setTimeout(r,ms));let t;for(let i=0;i<40&&!t;i++){await sl(300);try{t=(await(await fetch('http://127.0.0.1:9333/json')).json()).find(x=>x.type==='page')}catch{}}
const ws=new WebSocket(t.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);let id=0;const w={};const err=[];
ws.onmessage=m=>{const d=JSON.parse(m.data);if(d.id)w[d.id](d);else if(d.method==='Runtime.exceptionThrown')err.push(d.params.exceptionDetails.exception?.description)};
const c=(method,params={})=>new Promise(r=>{w[++id]=r;ws.send(JSON.stringify({id,method,params}))});
const ev=async e=>{const r=await c('Runtime.evaluate',{expression:e,returnByValue:true});return r.result.exceptionDetails?'ERR '+r.result.exceptionDetails.exception.description:r.result.result.value};
const shot=async n=>{const r=await c('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});fs.writeFileSync(S+'/'+n+'.png',Buffer.from(r.result.data,'base64'))};
const size=(w,h,m)=>c('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:!!m});
await c('Runtime.enable');await c('Page.enable');
const go=async u=>{await c('Page.navigate',{url:u});await sl(1500)};
const K="document.getElementById('kpis').innerText.replace(/\\n/g,' | ')";
const klik=(i,k)=>ev(`[...document.querySelectorAll('#${i} button')].find(b=>b.dataset.k==='${k}').click()`);
await size(1360,1750);await go(url);await shot('1');console.log('max',await ev(K));console.log(await ev("document.getElementById('idxTab').innerText"));
for(const k of['1M','3M','6M','YTD','1R','3L']){await klik('okres',k);console.log(k,await ev("document.getElementById('od').value"),await ev(K))}
await klik('podzial','spolka');await klik('okres','1R');await shot('2');
const prog="document.getElementById('progOpis').innerText+' | '+document.getElementById('progTab').innerText.replace(/\\n/g,' | ')";
console.log('prognoza',await ev(prog));
await ev("(()=>{const e=document.getElementById('progR');e.value=0;e.dispatchEvent(new Event('change'))})()");console.log('prognoza 0% (pierwsza i ostatnia kolumna równe)',await ev(prog));await ev("document.getElementById('progReset').click()");
await klik('zakladka','konta');console.log(await ev("document.getElementById('tab').innerText"));
await klik('zakladka','zamkniete');for(const k of['1R','Max']){await klik('okres',k);console.log('zamkniete',k,await ev("document.getElementById('sumaZam').innerText+' | '+document.getElementById('opcje').innerText+' | '+document.getElementById('kpis').lastChild.innerText.replace(/\\n/g,' ')"))}
await ev("document.querySelector('[data-s=z]').click()");await shot('6');console.log((await ev("document.getElementById('tab').innerText")).slice(0,900));await klik('okres','1R');
await klik('zakladka','miesiace');console.log((await ev("document.getElementById('tab').innerText")).slice(0,700));
await klik('zakladka','transakcje');console.log((await ev("document.getElementById('tab').innerText")).slice(0,700));
await klik('miara','zysk');await klik('zakladka','pozycje');await ev("document.querySelector('[data-t=\"LPP.PL\"]').click()");
await c('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'dark'}]});
const r=JSON.parse(await ev("JSON.stringify(document.querySelector('#c1 svg').getBoundingClientRect())"));
await c('Input.dispatchMouseEvent',{type:'mouseMoved',x:r.x+600,y:r.y+100});await shot('3');
await c('Input.dispatchMouseEvent',{type:'mousePressed',x:r.x+300,y:r.y+100,button:'left',clickCount:1});await c('Input.dispatchMouseEvent',{type:'mouseMoved',x:r.x+700,y:r.y+100,button:'left'});await c('Input.dispatchMouseEvent',{type:'mouseReleased',x:r.x+700,y:r.y+100,button:'left'});
console.log('brush',await ev("document.getElementById('od').value+' '+document.getElementById('do').value"));
await ev("document.getElementById('reset').click()");
// każda kombinacja konto/typ/miara/podział bez wyjątków i NaN
console.log('combo',await ev(`(()=>{const zle=[];for(const k of ['',...konta])for(const t of ['','STOCK','ETF'])for(const o of ['1M','YTD','Max'])for(const m of ['wartosc','zysk'])for(const p of ['lacznie','konto','spolka'])for(const z of ['pozycje','zamkniete','miesiace','transakcje','konta']){Object.assign(S,{konto:k,typ:t,okres:o,miara:m,podzial:p,tab:z});try{render()}catch(e){zle.push([k,t,o,m,p,z,e.message]);continue}if(/NaN|undefined|Infinity/.test(document.querySelector('main').innerHTML))zle.push([k,t,o,m,p,z])}for(const x of tick){Object.assign(S,START,{sp:[x],zamkn:true,tab:'pozycje'});render();if(/NaN|undefined|Infinity/.test(document.querySelector('main').innerHTML))zle.push(x)}Object.assign(S,START,{sp:[]});render();return JSON.stringify(zle.slice(0,8))+zle.length})()`));
await c('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'light'}]});
await size(390,1900,1);await go(url);await shot('4');console.log('overflow mobile',await ev("document.documentElement.scrollWidth+'/'+innerWidth"));
for(const z of['miesiace','transakcje','konta','pozycje']){await klik('zakladka',z);await size(320,1900,1);console.log('320',z,await ev("document.documentElement.scrollWidth+'/'+innerWidth"))}
await size(1360,900);await go(url2);await klik('podzial','konto');await shot('5');console.log('OKI',await ev("document.getElementById('konto').innerText.replace(/\\n/g,' | ')"),await ev("document.getElementById('uwagi').innerText"));
console.log('wyjatki',err);ws.close();ch.kill();process.exit();
