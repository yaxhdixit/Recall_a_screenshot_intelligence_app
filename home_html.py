"""Recall search page UI — served at /. Recent screenshots first."""

HOME_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Recall — your screenshots, remembered</title>
<style>
:root{--bg:#0b0e17;--card:#151a2b;--card2:#1b2138;--text:#eef1ff;--muted:#9aa3c0;
--accent:#7c5cff;--accent2:#00d4a6;--border:#262e4a}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:radial-gradient(1000px 500px at 80% -10%,#2a1e5e55,transparent),radial-gradient(800px 400px at 0% 0%,#003d3355,transparent),var(--bg);
color:var(--text);min-height:100vh}
header{max-width:1180px;margin:0 auto;padding:36px 20px 8px}
.logo{font-size:40px;font-weight:800;letter-spacing:-1px}
.logo span{background:linear-gradient(90deg,var(--accent),var(--accent2));
-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--muted);margin-top:4px;font-size:15px}
.bar{position:sticky;top:0;z-index:5;backdrop-filter:blur(14px);
background:#0b0e17cc;border-bottom:1px solid var(--border)}
.bar-in{max-width:1180px;margin:0 auto;padding:14px 20px}
.search{display:flex;gap:10px}
.search input{flex:1;padding:14px 18px;font-size:16px;color:var(--text);
background:var(--card);border:1px solid var(--border);border-radius:14px;outline:none}
.search input:focus{border-color:var(--accent);box-shadow:0 0 0 3px #7c5cff33}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.chip{padding:6px 14px;border-radius:999px;border:1px solid var(--border);
background:var(--card);color:var(--muted);cursor:pointer;font-size:13px;transition:.15s}
.chip:hover{color:var(--text);border-color:var(--accent)}
.chip.on{background:linear-gradient(90deg,var(--accent),#5a3df0);color:#fff;border-color:transparent}
main{max-width:1180px;margin:0 auto;padding:22px 20px 60px}
.meta{color:var(--muted);font-size:13px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px}
.card{background:var(--card);border:1px solid var(--border);border-radius:18px;
overflow:hidden;transition:.18s;display:flex;flex-direction:column}
.card:hover{transform:translateY(-3px);border-color:#3a4670;box-shadow:0 14px 34px #0009}
.thumb{width:100%;height:190px;object-fit:cover;object-position:top;cursor:zoom-in;background:#0e1220}
.body{padding:14px 16px 16px;display:flex;flex-direction:column;gap:8px;flex:1}
.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.badge{font-size:11px;font-weight:700;letter-spacing:.4px;text-transform:uppercase;
padding:3px 10px;border-radius:999px;color:#0b0e17}
.when{color:var(--muted);font-size:12px;margin-left:auto}
.summary{font-weight:650;font-size:15px;line-height:1.4}
.pills{display:flex;gap:6px;flex-wrap:wrap}
.pill{font-size:12px;padding:3px 9px;border-radius:8px;background:var(--card2);
border:1px solid var(--border);color:#cdd5f5}
.pill b{color:var(--accent2);font-weight:600}
.tags{color:var(--muted);font-size:12px}
details{margin-top:auto}summary{cursor:pointer;color:var(--accent2);font-size:13px}
pre{white-space:pre-wrap;font-family:inherit;font-size:13px;color:#c6cdea;
background:#0e1220;border:1px solid var(--border);border-radius:10px;padding:10px;max-height:220px;overflow:auto}
.empty{text-align:center;color:var(--muted);padding:70px 0;font-size:16px}
#light{position:fixed;inset:0;background:#05070fd9;display:none;z-index:50;
align-items:center;justify-content:center;padding:24px;cursor:zoom-out}
#light img{max-width:100%;max-height:100%;border-radius:14px;box-shadow:0 30px 80px #000}
footer{color:#5b6484;text-align:center;font-size:12px;padding:0 20px 34px}
</style></head><body>
<header><div class="logo">📸 <span>Recall</span></div>
<div class="sub">Every screenshot you take — read, categorised and searchable. Newest first.</div></header>
<div class="bar"><div class="bar-in">
<div class="search"><input id="q" placeholder="Search your screenshots…  try: train ticket, invoice, ₹, OTP, meeting" autocomplete="off"></div>
<div class="chips" id="chips"></div></div></div>
<main><div class="meta" id="meta"></div><div class="grid" id="out"></div></main>
<footer>Recall runs on your own machine — your screenshots never leave it. ₹0, forever.</footer>
<div id="light" onclick="this.style.display='none'"><img id="lightImg"></div>
<script>
const q=document.getElementById('q'),out=document.getElementById('out'),
chips=document.getElementById('chips'),meta=document.getElementById('meta');
let cat='',key=localStorage.getItem('recall_key')||'';
const COLORS={receipt:'#00d4a6',ticket:'#ffb020',otp:'#ff5c7a',chat:'#4da3ff',
job:'#b388ff',code:'#69f0ae',document:'#ffd54f',shopping:'#ff8a65',
social:'#f48fb1',other:'#9aa3c0'};
const esc=s=>(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function ago(ts){if(!ts)return'';const d=(Date.now()/1000-ts);
if(d<60)return'just now';if(d<3600)return Math.floor(d/60)+'m ago';
if(d<86400)return Math.floor(d/3600)+'h ago';if(d<604800)return Math.floor(d/86400)+'d ago';
return new Date(ts*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});}
function pills(e){if(!e)return'';let h='';
const add=(label,vals)=>{(vals||[]).slice(0,4).forEach(v=>h+=`<span class="pill"><b>${label}</b> ${esc(String(v))}</span>`)};
add('₹',e.amounts);add('📅',e.dates);add('🔗',e.links);add('📞',e.phones);
add('✉️',e.emails);add('🆔',e.ids);add('📍',e.places);
return h?`<div class="pills">${h}</div>`:'';}
async function run(){
const url='/search?q='+encodeURIComponent(q.value)+(cat?'&category='+encodeURIComponent(cat):'')+(key?'&key='+encodeURIComponent(key):'');
let r=await fetch(url);
if(r.status===401){const k=prompt('Enter your Recall API key (INGEST_API_KEY from .env):');
if(k){key=k.trim();localStorage.setItem('recall_key',key);return run();}}
const d=await r.json();const items=d.results||[];
const cats=d.categories||{};const total=Object.values(cats).reduce((a,b)=>a+b,0);
chips.innerHTML=`<button class="chip ${cat===''?'on':''}" onclick="setCat('')">All · ${total}</button>`+
Object.entries(cats).map(([c,n])=>`<button class="chip ${cat===c?'on':''}" onclick="setCat('${esc(c)}')">${esc(c)} · ${n}</button>`).join('');
meta.textContent=items.length?`Showing ${items.length} screenshot${items.length>1?'s':''} — most recent at the top`:'';
out.innerHTML=items.map(i=>`<article class="card">
<img class="thumb" loading="lazy" src="/image/${i.id}${key?'?key='+encodeURIComponent(key):''}"
onclick="zoom(this.src)" onerror="this.style.display='none'">
<div class="body"><div class="row">
<span class="badge" style="background:${COLORS[i.category]||COLORS.other}">${esc(i.category||'other')}</span>
<span class="when">${ago(i.received_at)}${i.captured_at?' · '+esc(i.captured_at):''}</span></div>
<div class="summary">${esc(i.summary||'(no summary)')}</div>
${pills(i.entities)}
${(i.action_items||[]).length?`<div class="tags">✅ ${i.action_items.map(esc).join(' · ')}</div>`:''}
${(i.tags||[]).length?`<div class="tags">${i.tags.map(t=>'#'+esc(t)).join(' ')}</div>`:''}
<details><summary>Full text</summary><pre>${esc(i.full_text||'')}</pre></details>
</div></article>`).join('')||
'<div class="empty">Nothing here yet.<br>Take a screenshot on your phone — it will appear at the top within seconds. 📸</div>';
}
function setCat(c){cat=c;run();}
function zoom(src){document.getElementById('lightImg').src=src;
document.getElementById('light').style.display='flex';}
let t;q.addEventListener('input',()=>{clearTimeout(t);t=setTimeout(run,250);});
run();setInterval(()=>{if(!q.value&&!cat)run();},20000);
</script></body></html>"""
