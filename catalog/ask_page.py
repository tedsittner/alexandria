"""The "Ask Alex" page (/ask/). build.py calls render(page); the page talks to /api/ask/ (ask.py on the Pi)."""
from design import HOME_NAME

EXAMPLES = [
    "How long should water be boiled to make it safe to drink?",
    "How do I treat a second-degree burn?",
    "What size wire for a 30 amp 12 volt circuit?",
    "How do I can green beans safely?",
]


def render(page):
    ex = "".join('<button type="button" class="chip qex">%s</button>' % q for q in EXAMPLES)
    body = ('<nav class="crumb" aria-label="Where you are"><a href="../">%s</a></nav>' % HOME_NAME +
            '<h1>Ask Alex</h1><p class="lede">Answers written from passages in the library, with numbered sources.</p>'
            '<p class="note" id="kstate">Checking the language model&hellip;</p>'
            '<form id="kform" class="ask" autocomplete="off">'
            '<label class="vh" for="kq">Your question</label>'
            '<textarea id="kq" rows="2" maxlength="500" placeholder="Ask a question in plain words"></textarea>'
            '<div class="krow"><label class="kchk"><input type="checkbox" id="kkiwix" checked> Also search the Kiwix books '
            '(encyclopedias, medical references)</label>'
            '<span class="kbtns"><button type="submit" id="kgo">Ask</button>'
            '</span></div></form>'
            '<div class="chips kex">%s</div>'
            '<div id="kbox"></div>'
            '<p class="note">How it works: your key words are searched in the PDFs (and the Kiwix books if ticked), a short passage '
            'is taken from each of the best matches, and the model is told to answer only from those passages and number them. '
            'If nothing matches, no answer is written. One question at a time; an answer takes about a minute. For a word-for-word '
            'search use <a href="../search/?t=text">Search, Inside the books</a>. The Search page also has an Ask Alex tab, '
            'so one box covers titles, the words inside the books and questions.</p>') % ex
    css = ('<style>.ask textarea{width:100%;box-sizing:border-box;min-height:64px;padding:12px;background:var(--panel);'
           'border:1px solid var(--line);border-radius:10px;color:var(--ink);font:17px/1.4 var(--sans);resize:vertical}'
           '.krow{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin:10px 0}'
           '.kchk{display:flex;gap:8px;align-items:center;color:var(--ink2);font-size:14.5px;min-height:44px} .kchk input{accent-color:var(--paper);width:20px;height:20px}'
           '.kbtns{display:flex;gap:8px} .kbtns button{height:46px;padding:0 22px;border-radius:10px;border:0;'
           'background:var(--paper);color:var(--ink0);font:700 15px var(--sans);cursor:pointer} .kbtns button:disabled{opacity:.5}'
           '.kbtns .ghost{background:var(--panel);color:var(--ink2);border-color:var(--line);font-weight:400}'
           '.kex{margin:2px 0 12px} .kex .chip{cursor:pointer;font:14px var(--sans)}'
           '[hidden]{display:none!important}</style>')
    return page("Ask Alex — Alexandria", css + body, 1, tab="ask", scripts='<script src="../assets/askalex.js" defer></script>\n<script src="../assets/ask.js" defer></script>\n')
