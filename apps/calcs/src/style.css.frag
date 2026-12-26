<style>
/* Layout: one column instrument in the Alexandria calculator family — header strip, tool tabs, one input card and one result card per tool. */
:root{
  --bg:#f1f3f4; --surface:#ffffff; --ink:#1a1d21; --muted:#5b636b; --line:#d6dbe0;
  --tape:#f2c230; --tape-ink:#1a1d21; --tint:#fcf1c8; --focus:#8a5d00; --warn:#b3261e; --ok:#1f7a3f;
  --f-display:"Bahnschrift","DIN Alternate","Roboto Condensed","Arial Narrow",system-ui,sans-serif;
  --f-body:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --f-num:ui-monospace,"SF Mono","Cascadia Mono","Roboto Mono",Menlo,Consolas,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#121416; --surface:#1b1e22; --ink:#e8eaed; --muted:#9aa2ab; --line:#2d3238;
  --tape:#e3b21f; --tape-ink:#121416; --tint:#3a3116; --focus:#f0c84a; --warn:#ff8a80; --ok:#6fcf8f; color-scheme:dark }}
:root[data-theme="dark"]{
  --bg:#121416; --surface:#1b1e22; --ink:#e8eaed; --muted:#9aa2ab; --line:#2d3238;
  --tape:#e3b21f; --tape-ink:#121416; --tint:#3a3116; --focus:#f0c84a; --warn:#ff8a80; --ok:#6fcf8f; color-scheme:dark }
*{box-sizing:border-box}
[hidden]{display:none!important}
body{background:var(--bg);color:var(--ink);font:15px/1.45 var(--f-body);
  padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:20px 40px}
.wrap{max-width:760px;margin:0 auto;display:grid;gap:16px}
header{display:grid;gap:10px}
.kicker{font:600 .72rem/1 var(--f-body);letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0}
h1{font:600 2rem/1.05 var(--f-display);margin:0;text-wrap:balance}
.lede{margin:0;color:var(--muted);max-width:62ch}
.blade{height:26px;border-radius:3px;background-color:var(--tape);
  background-image:repeating-linear-gradient(90deg,var(--tape-ink) 0 1.5px,transparent 1.5px 64px),repeating-linear-gradient(90deg,var(--tape-ink) 0 1px,transparent 1px 16px),repeating-linear-gradient(90deg,var(--tape-ink) 0 1px,transparent 1px 4px);
  background-size:100% 100%,100% 46%,100% 20%;background-repeat:no-repeat}
nav{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:6px}
nav button{font:600 .9rem/1 var(--f-display);padding:11px 6px;border-radius:6px;border:1px solid var(--line);background:var(--surface);color:var(--ink);cursor:pointer}
nav button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:14px;display:grid;gap:12px}
h2{font:600 1.15rem/1.2 var(--f-display);margin:0}
.sub{margin:0;font-size:.88rem;color:var(--muted);max-width:66ch}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px 14px}
label{display:grid;gap:4px;font-size:.84rem;color:var(--muted)}
input,select{width:100%;min-width:0;font:500 1rem/1.3 var(--f-num);padding:9px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
select{font-family:var(--f-body)}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chips button{font:600 .82rem/1 var(--f-body);padding:8px 10px;border-radius:999px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
.chips button[aria-pressed="true"]{background:var(--tape);color:var(--tape-ink);border-color:var(--tape)}
.out{background:var(--tint);border:1px solid var(--tape);border-radius:8px;padding:12px 14px;display:grid;gap:8px}
.big{font:600 1.5rem/1.2 var(--f-num);font-variant-numeric:tabular-nums}
.big small{font:600 .9rem/1 var(--f-body);color:var(--muted);margin-left:.35em}
.rows{display:grid;gap:4px}
.rows div{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid var(--line);padding:4px 0;font-size:.92rem}
.rows div:last-child{border-bottom:0}
.rows b{font:600 .95rem/1.3 var(--f-num);font-variant-numeric:tabular-nums;text-align:right}
.note{margin:0;font-size:.84rem;color:var(--muted);max-width:68ch}
.warn{color:var(--warn);font-weight:600}
.okc{color:var(--ok);font-weight:600}
table{border-collapse:collapse;width:100%;font-size:.88rem}
td,th{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line)}
th{font:600 .72rem/1 var(--f-body);letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
td.n{font-family:var(--f-num);text-align:right;font-variant-numeric:tabular-nums}
tr.pick td{background:var(--tint)}
.tbl{overflow-x:auto}
.oils{display:grid;gap:6px}
.oil{display:grid;grid-template-columns:minmax(0,1fr) 7rem auto;gap:8px;align-items:center}
.oil button{font:600 .8rem/1 var(--f-body);padding:8px 10px;border-radius:5px;border:1px solid var(--line);background:transparent;color:var(--muted);cursor:pointer}
.add{justify-self:start;font:600 .85rem/1 var(--f-body);padding:9px 12px;border-radius:6px;border:1px solid var(--ink);background:transparent;color:var(--ink);cursor:pointer}
footer{font-size:.82rem;color:var(--muted);border-top:1px solid var(--line);padding-top:12px}
footer p{margin:0 0 6px;max-width:70ch}
</style>