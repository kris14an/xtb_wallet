// Wgrywanie raportu XTB. Wspólne dla dashboardu i strony z komunikatem; potrzebuje #plik, #wgraj i #wgrajInfo.
{const plik=document.getElementById('plik'),guzik=document.getElementById('wgraj'),info=document.getElementById('wgrajInfo');
const pisz=t=>{info.textContent=t;info.hidden=!t},czekaj=ms=>new Promise(r=>setTimeout(r,ms));
guzik.hidden=location.protocol==='file:';
guzik.onclick=()=>plik.click();
plik.onchange=async()=>{
 const f=plik.files[0];if(!f)return;
 guzik.disabled=true;pisz('Wysyłam raport…');
 try{
  if(f.size>20*1024*1024)throw Error('Plik jest za duży (limit 20 MB).');
  let r;try{r=await fetch('/raport',{method:'POST',headers:{'X-Portfel':'1','Content-Type':'application/zip'},body:await f.arrayBuffer()})}
  catch{throw Error('Nie udało się wysłać pliku. Sprawdź połączenie i spróbuj ponownie.')}
  if(!r.ok)throw Error(await r.text()||'Serwer odrzucił plik.');
  const o=await r.json();pisz(o.tekst+' Przeliczam dashboard, strona odświeży się sama…');
  for(let i=0;i<120;i++){await czekaj(2000);
   try{const w=await fetch('/wersja');if(w.ok&&(await w.text()).endsWith('-'+o.raport)){location.reload();return}}catch{}}
  throw Error('Raport jest zapisany, ale przeliczanie trwa dłużej niż zwykle. Odśwież stronę za kilka minut.')
 }catch(e){pisz(e.message)}
 guzik.disabled=false;plik.value=''}}
