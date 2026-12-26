"""Shared shell for the Alexandria calculator pages (same look as field.html)."""
STYLE = open(__file__.replace("shell.py", "style.css.frag")).read()
EXTRA_CSS = """<style>
.kicker a{color:inherit;text-decoration:none}.kicker a:hover{text-decoration:underline}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.lst{display:grid;gap:6px}.lrow{display:grid;grid-template-columns:minmax(0,1.6fr) repeat(3,minmax(0,1fr)) auto;gap:6px;align-items:center}
.lrow button,.mini{font:600 .8rem/1 var(--f-body);padding:8px 10px;border-radius:5px;border:1px solid var(--line);background:transparent;color:var(--muted);cursor:pointer}
.bar{height:10px;border-radius:5px;background:var(--line);overflow:hidden}.bar i{display:block;height:100%;background:var(--tape)}
canvas{width:100%;display:block}
.chk{display:flex;gap:8px;align-items:center;font-size:.88rem;color:var(--ink)}
.chk input{width:auto}
details.ref{font-size:.86rem;color:var(--muted)}details.ref summary{cursor:pointer;font-weight:600}
</style>"""


def page(fname, title, lede, tabs, sections, script, footer, store_key):
    """tabs: [(id, label)]; sections: {id: html}; script: page JS (runs inside the shared helpers)."""
    nav = "".join('<button type="button" data-t="%s">%s</button>' % (t, l) for t, l in tabs)
    secs = "".join('<section class="panel" id="p-%s"%s>%s</section>' % (t, "" if i == 0 else " hidden", sections[t])
                   for i, (t, _) in enumerate(tabs))
    tab_ids = ",".join('"%s"' % t for t, _ in tabs)
    helpers = """
const $=s=>document.querySelector(s);
const num=id=>{const e=$("#"+id);if(!e)return NaN;const v=parseFloat(String(e.value).replace(/,/g,""));return isFinite(v)?v:NaN;};
const f=(x,d=1)=>isFinite(x)?x.toLocaleString("en-US",{maximumFractionDigits:d,minimumFractionDigits:0}):"—";
const rows=a=>'<div class="rows">'+a.map(([k,v])=>`<div><span>${k}</span><b>${v}</b></div>`).join("")+"</div>";
const big=(v,u)=>`<div class="big">${v}<small>${u}</small></div>`;
const on=(ids,fn)=>ids.forEach(id=>{const e=$("#"+id);if(e)e.addEventListener("input",fn);});
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let S={tab:null};try{Object.assign(S,JSON.parse(localStorage.getItem("%(key)s")||"{}"))}catch(e){}
const save=()=>{try{localStorage.setItem("%(key)s",JSON.stringify(S))}catch(e){}};
const TABS=[%(tabs)s];
function setTab(t){if(!TABS.includes(t))t=TABS[0];S.tab=t;save();
  document.querySelectorAll("#tabs button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.t===t?"true":"false"));
  TABS.forEach(x=>$("#p-"+x).hidden=x!==t);try{history.replaceState(null,"","#"+t)}catch(e){}
  if(window.__onTab)window.__onTab(t);}
document.querySelectorAll("#tabs button").forEach(b=>b.onclick=()=>setTab(b.dataset.t));
window.addEventListener("hashchange",()=>setTab(location.hash.slice(1)));
function chips(sel,cb){document.querySelectorAll(sel+" button").forEach(b=>b.onclick=()=>{
  Object.entries(b.dataset).forEach(([k,v])=>{const e=$("#"+k);if(e)e.value=v;});
  document.querySelectorAll(sel+" button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));cb();});}
""" % {"key": store_key, "tabs": tab_ids}
    html = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Alexandria %(title)s</title>
%(style)s
%(extra)s
</head>
<body>
<div class="wrap">
  <header>
    <p class="kicker"><a href="/calc/">Alexandria · Offline calculators</a></p>
    <h1>%(title)s</h1>
    <p class="lede">%(lede)s</p>
    <div class="blade" aria-hidden="true"></div>
  </header>
  <nav id="tabs" aria-label="Calculator">%(nav)s</nav>
  %(secs)s
  <footer>%(footer)s</footer>
</div>
<script>
(function(){
%(helpers)s
%(script)s
setTab((location.hash||"").slice(1)||S.tab);
})();
</script>
</body>
</html>
""" % dict(title=title, lede=lede, style=STYLE, extra=EXTRA_CSS, nav=nav, secs=secs, helpers=helpers, script=script, footer=footer)
    open(fname, "w", encoding="utf-8").write(html)
    return html
