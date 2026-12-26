#!/usr/bin/env python3
"""Alexandria "Ask Alex": answers a question from passages found in the library, with sources.

Runs on the Pi as the 'ask' system user (ask.service), on 127.0.0.1:8092 behind nginx at /api/ask/.
Python standard library only. For each question it:
  1. pulls the key words out of the question,
  2. finds the best-matching pages in the PDF index (/srv/library/_system/search/pdf.sqlite, read-only)
     and, if asked, the best articles in the Kiwix books (kiwix-serve full-text search),
  3. cuts a short passage around the matching words from each,
  4. hands the passages to a language model with orders to answer only from them and cite them, and streams
     the answer back. The model is llama-server at ASK_LLM (the Pi's own, 127.0.0.1:8093, or the Jetson,
     10.43.0.2:8093, since 5 Nov). When ASK_LLM_FALLBACK is set and ASK_LLM doesn't answer its /health
     within a second, the fallback (the Pi's own model) answers instead, slower.
The sources go to the page first, so they show up before the model starts writing.
If nothing in the library matches, the model is not asked at all.

Endpoints (GET, JSON):
  /api/ask/status            model name, whether it is loaded, whether a question is being answered
  /api/ask/ask?q=...&kiwix=1 newline-delimited JSON events: stage, sources, t (answer text), done, busy, error
"""
import html.parser, json, os, re, sqlite3, threading, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("PDFSEARCH_DB", "/srv/library/_system/search/pdf.sqlite")
PORT = int(os.environ.get("ASK_PORT", "8092"))
LLM = os.environ.get("ASK_LLM", "http://127.0.0.1:8093")
LLM_NAME = os.environ.get("ASK_LLM_NAME", "")                 # which machine ASK_LLM is, e.g. Jetson ("" = don't say)
LLM_MODEL = os.path.basename(os.environ.get("ASK_LLM_MODEL", ""))   # model file on that machine ("" = MODEL)
FALLBACK = os.environ.get("ASK_LLM_FALLBACK", "")            # e.g. http://127.0.0.1:8093, the Pi's own model
FALLBACK_NAME = os.environ.get("ASK_LLM_FALLBACK_NAME", "Pi")
KIWIX = os.environ.get("ASK_KIWIX", "http://127.0.0.1:8080/kiwix")
KIWIX_BOOKS = [b for b in os.environ.get("ASK_KIWIX_BOOKS", "").split(",") if b.strip()]   # empty = all English books
MODEL = os.path.basename(os.environ.get("MODEL", "")) or "unknown model"
N_PDF = int(os.environ.get("ASK_PDF_PASSAGES", "4"))
N_KIWIX = int(os.environ.get("ASK_KIWIX_PASSAGES", "2"))
WORDS = int(os.environ.get("ASK_PASSAGE_WORDS", "140"))
MAX_TOKENS = int(os.environ.get("ASK_MAX_TOKENS", "400"))
SHIFT = 1 << 20
BUSY = threading.Lock()

SYSTEM = (
    "You are the reference librarian for Alexandria, an offline library. Answer the question using ONLY the "
    "numbered excerpts you are given.\n"
    "Rules:\n"
    "- After each fact, put the number of the excerpt it came from in brackets, like [2].\n"
    "- If the excerpts do not answer the question, say so in one sentence and stop. Do not answer from your own knowledge.\n"
    "- Never give a dose, amount, ratio, temperature or time unless it is in an excerpt, and then copy it exactly.\n"
    "- Give each fact once. If several excerpts say the same thing, cite them together, like [1][6].\n"
    "- Only if excerpts give different numbers or advice for the same thing, say so and give both. Otherwise do not "
    "comment on the excerpts, on which ones agree, or on which ones leave something out.\n"
    "- Be brief: at most 100 words, in plain sentences or a short list. Stop when the question is answered: no summary "
    "or closing note. Use American spelling.")

STOP = set("""a about above after again against all am an and any are as at be because been before being below between
both but by can could did do does doing down during each few for from further had has have having he her here hers
herself him himself his how i if in into is it its itself just me more most my myself no nor not of off on once only
or other our ours ourselves out over own same she should so some such than that the their theirs them themselves then
there these they this those through to too under until up very was we were what when where which while who whom why
will with would you your yours yourself yourselves tell explain describe need want know best way ways good get got
please much many per use using used thing things something anyone someone one ones also like make sure find""".split())
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’-]*")


QPHRASE = re.compile(r"\b(?:how (?:long|much|many|often|far|soon)|what kind of|is it (?:safe|ok|okay) to)\b", re.I)


def keywords(q):
    out = []
    for w in WORD.findall(QPHRASE.sub(" ", q)):
        w = w.lower().replace("’", "'").strip("'-")
        if w.endswith("'s"):
            w = w[:-2]
        if len(w) < 2 or w in STOP or w in out:
            continue
        out.append(w)
    return out[:10]


def stem_prefix(t):
    """Loose match for a key word inside passage text: porter stemming means 'canning' also found 'canned'."""
    return t if len(t) <= 4 else t[:max(4, len(t) - 3)]


def window(text, terms, n=WORDS):
    """The n-word stretch of text that holds the most of the key words."""
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)           # words split across lines by a hyphen
    words = text.split()
    if len(words) <= n:
        return " ".join(words)
    pre = [stem_prefix(t) for t in terms]
    hit = []
    for i, w in enumerate(words):
        lw = re.sub(r"[^a-z0-9]", "", w.lower())
        for k, p in enumerate(pre):
            if lw.startswith(p):
                hit.append((i, k))
                break
    if not hit:
        return " ".join(words[:n])
    best, best_score = 0, -1
    for i, _ in hit:
        s = max(0, i - 12)
        inside = [k for j, k in hit if s <= j < s + n]
        score = len(set(inside)) * 100 + len(inside)
        if score > best_score:
            best, best_score = s, score
    s = min(best, len(words) - n)
    return ("… " if s else "") + " ".join(words[s:s + n]) + (" …" if s + n < len(words) else "")


def fts(terms):
    return ['"%s"' % t.replace('"', "") for t in terms]


def pdf_url(path, page, terms):
    inner = "/files/" + "/".join(urllib.parse.quote(seg, safe="") for seg in path.split("/"))
    return "/pdfjs/web/viewer.html?file=%s#page=%d&search=%s" % (
        urllib.parse.quote(inner, safe="/"), page, urllib.parse.quote(" ".join(terms)))


def pdf_passages(terms, shelf="", item="", y0=None, y1=None):
    """Best pages in the PDF index: all words first, then any of them; at most 2 pages per PDF.
    shelf, item and the year range narrow it the same way Advanced search does."""
    if not terms or not os.path.exists(DB):
        return [], "no index"
    c = sqlite3.connect("file:%s?mode=ro&immutable=1" % urllib.parse.quote(DB), uri=True)
    c.execute("PRAGMA cache_size=-32768")
    conds, fargs = [], []
    if shelf:
        conds.append("shelf = ?"); fargs.append(shelf)
    if item:
        conds.append("item = ?"); fargs.append(item)
    if y0 is not None:
        conds.append("year >= ?"); fargs.append(y0)
    if y1 is not None:
        conds.append("year <= ?"); fargs.append(y1)
    filt = (" AND (rowid >> 20) IN (SELECT id FROM docs WHERE %s)" % " AND ".join(conds)) if conds else ""

    def run(expr, limit_s):
        t0 = time.time()
        c.set_progress_handler(lambda: 1 if time.time() - t0 > limit_s else 0, 20000)
        try:
            return c.execute("SELECT rowid FROM pages WHERE pages MATCH ?%s ORDER BY rank LIMIT 80" % filt,
                             [expr] + fargs).fetchall()
        except sqlite3.OperationalError:
            return None                                          # too slow (interrupted) or unreadable
        finally:
            c.set_progress_handler(None, 0)

    t = fts(terms)
    how = "all words"
    rows = run(" AND ".join(t), 5.0) if len(t) > 1 else run(t[0], 5.0)
    if rows is not None and len(rows) < 3 and len(t) > 1:
        more = run("(" + " OR ".join(t) + ")", 6.0)
        if more is None:                                         # OR over common words is too slow: rarest-looking words
            longest = sorted(t, key=len, reverse=True)[:2]
            more = run(" AND ".join(longest), 4.0) or []
        seen = {r[0] for r in rows}
        rows += [r for r in more if r[0] not in seen]
        how = "some of the words"
    rows = rows or []
    out, per_doc = [], {}
    for (rowid,) in rows:
        d, pg = rowid >> 20, rowid & (SHIFT - 1)
        if per_doc.get(d, 0) >= 2:
            continue
        meta = c.execute("SELECT path, title, item_title, year FROM docs WHERE id=?", (d,)).fetchone()
        body = c.execute("SELECT body FROM pages WHERE rowid=?", (rowid,)).fetchone()
        if not meta or not body or not body[0].strip():
            continue
        per_doc[d] = per_doc.get(d, 0) + 1
        out.append(dict(kind="pdf", title=meta[1], where="page %d" % pg, collection=meta[2] or "", year=meta[3],
                        href=pdf_url(meta[0], pg, terms), text=window(body[0], terms)))
        if len(out) >= N_PDF:
            break
    c.close()
    return out, how


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, a):
        if tag in ("script", "style", "noscript", "head", "nav"):
            self.skip += 1
        elif tag in ("p", "br", "li", "h1", "h2", "h3", "h4", "tr", "div"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "head", "nav") and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip:
            self.parts.append(d)


ATOM = "{http://www.w3.org/2005/Atom}"
_EN = {"t": 0.0, "names": []}


def english_books():
    """The URL names of the English books, from kiwix-serve's catalog; refreshed every 10 minutes.
    kiwix-serve refuses a search across books in different languages ("invalid request"), and
    books.filter.lang=eng does not get round that (the TED talks book is 'mul'), so a search names its books.
    The usable name is the last part of the entry's text/html link, not the entry's <name> (see games.md)."""
    if KIWIX_BOOKS:
        return KIWIX_BOOKS
    if time.time() - _EN["t"] < 600 and _EN["names"]:
        return _EN["names"]
    names = []
    try:
        with urllib.request.urlopen(KIWIX + "/catalog/v2/entries?count=-1&lang=eng", timeout=10) as r:
            root = ET.fromstring(r.read())
        for e in root.iter(ATOM + "entry"):
            lang = (e.findtext(ATOM + "language") or e.findtext("{http://purl.org/dc/terms/}language") or "").strip()
            if lang and lang != "eng":
                continue                              # several languages: would make the search invalid again
            for l in e.findall(ATOM + "link"):
                if l.get("type") == "text/html" and "/content/" in (l.get("href") or ""):
                    names.append(l.get("href").rstrip("/").rsplit("/", 1)[-1])
                    break
    except Exception:
        return _EN["names"]                           # keep the last good list if the catalog doesn't answer
    _EN.update(t=time.time(), names=sorted(set(names)))
    return _EN["names"]


def kiwix_search(pattern, names):
    p = [("pattern", pattern), ("format", "xml"), ("pageLength", "15")] + [("books.name", b) for b in names]
    with urllib.request.urlopen(KIWIX + "/search?" + urllib.parse.urlencode(p), timeout=20) as r:
        return ET.fromstring(r.read())


def kiwix_passages(terms):
    """Best articles in the Kiwix books, one per book, through kiwix-serve's own full-text search.
    All the key words first; if no article has them all, the first three (the question's main words)."""
    if not terms or N_KIWIX <= 0:
        return []
    names = english_books()
    if not names:
        return []
    root = None
    for words in ([terms] + ([terms[:3]] if len(terms) > 3 else [])):
        try:
            root = kiwix_search(" ".join(words), names)
        except Exception:
            root = None
        if root is not None and root.find(".//item") is not None:
            break
    if root is None:
        return []
    out, books = [], set()
    for it in root.iter("item"):
        link = urllib.parse.unquote(urllib.parse.urlparse((it.findtext("link") or "").strip()).path)
        book = (it.findtext("book/title") or "").strip()
        m = re.match(r"^(?:%s)?/content/([^/]+)/(.+)$" % re.escape(urllib.parse.urlparse(KIWIX).path), link)
        if not m or m.group(1) in books:
            continue
        try:
            with urllib.request.urlopen(KIWIX + "/content/%s/%s" % (m.group(1), urllib.parse.quote(m.group(2))),
                                        timeout=6) as r:
                page = r.read(2_000_000).decode("utf-8", "replace")
        except Exception:
            continue
        tp = _Text()
        tp.feed(page)
        text = re.sub(r"[ \t\r\f\v]+", " ", "".join(tp.parts))
        if len(text.split()) < 30:
            continue
        books.add(m.group(1))
        out.append(dict(kind="kiwix", title=(it.findtext("title") or "").strip(), where=book or m.group(1),
                        collection=book, year=None, href="/kiwix/viewer#%s/%s" % (m.group(1), urllib.parse.quote(m.group(2))),
                        text=window(text, terms)))
        if len(out) >= N_KIWIX:
            break
    return out


def healthy(url, timeout):
    try:
        with urllib.request.urlopen(url + "/health", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def short(m):
    return re.sub(r"-Q\d.*$", "", re.sub(r"\.gguf$", "", m or ""))


def servers():
    """The model servers to try, in order: (url, machine, model file)."""
    out = [(LLM, LLM_NAME, LLM_MODEL or MODEL)]
    if FALLBACK and FALLBACK != LLM:
        out.append((FALLBACK, FALLBACK_NAME, MODEL))
    return out


def pick():
    """The first model server that answers /health: 1 s for the main one when there is a fallback."""
    for i, s in enumerate(servers()):
        if healthy(s[0], 1.0 if (FALLBACK and i == 0) else 2):
            return s
    return None


def label(s):
    """'Qwen3-4B-Instruct-2507 (Jetson)', the way the page shows a model."""
    if not s:
        return short(LLM_MODEL or MODEL)
    return short(s[2]) + (" (%s)" % s[1] if s[1] else "")


def llm_ok():
    return pick() is not None


def prompt(q, sources):
    ex = []
    for i, s in enumerate(sources, 1):
        label = s["title"] + (" — " + s["where"] if s["where"] else "")
        if s["kind"] == "pdf" and s["collection"]:
            label += " (" + s["collection"] + ")"
        ex.append("[%d] %s\n%s" % (i, label, s["text"]))
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": "Excerpts:\n\n" + "\n\n".join(ex) + "\n\nQuestion: " + q}]


class ThinkFilter:
    """Drops a leading <think>…</think> block (Qwen3 can write one, even empty) from the streamed answer."""
    def __init__(self):
        self.state, self.buf = "start", ""

    def feed(self, piece):
        if self.state == "out":
            return piece
        self.buf += piece
        if self.state == "start":
            s = self.buf.lstrip()
            if len(s) < 7 and "<think>".startswith(s):
                return ""                                         # can't tell yet
            if not s.startswith("<think>"):
                self.state, out, self.buf = "out", self.buf, ""
                return out
            self.state, self.buf = "think", s[7:]
        if "</think>" in self.buf:
            self.state, out, self.buf = "out", self.buf.split("</think>", 1)[1].lstrip(), ""
            return out
        return ""

    def flush(self):
        out = self.buf if self.state == "start" else ""
        self.buf = ""
        return out


def generate(messages, url=LLM):
    """Stream the answer from llama-server; yields text pieces, then a dict of timings."""
    body = json.dumps({"messages": messages, "stream": True, "max_tokens": MAX_TOKENS, "temperature": 0.2,
                       "top_p": 0.9, "cache_prompt": True,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(url + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=600)
    try:
        strip = ThinkFilter()
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                ev = json.loads(data)
            except ValueError:
                continue
            if ev.get("timings"):
                yield {"timings": ev["timings"]}
            for ch in ev.get("choices") or []:
                piece = strip.feed((ch.get("delta") or {}).get("content") or "")
                if piece:
                    yield piece
        rest = strip.flush()
        if rest:
            yield rest
    finally:
        r.close()                                                 # closing the connection stops the model


class H(BaseHTTPRequestHandler):
    server_version = "alexandria-ask"

    gone = False                                                  # the reader's connection broke

    def send(self, ev):
        try:
            self.wfile.write((json.dumps(ev, ensure_ascii=False) + "\n").encode("utf-8"))
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            self.gone = True
            raise

    def json_reply(self, body, code=200):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        name = u.path.rstrip("/").rsplit("/", 1)[-1]
        p = urllib.parse.parse_qs(u.query)
        if name == "status":
            s = pick()
            return self.json_reply({"model": label(s), "ready": s is not None, "busy": BUSY.locked(),
                                    "machine": s[1] if s else "", "index": os.path.exists(DB)})
        if name != "ask":
            return self.json_reply({"error": "not found"}, 404)
        q = (p.get("q") or [""])[0].strip()[:500]
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            def year(k):
                v = (p.get(k) or [""])[0].strip()
                return int(v) if v.isdigit() else None
            self.answer(q, (p.get("kiwix") or ["1"])[0] == "1", (p.get("shelf") or [""])[0][:80],
                        (p.get("item") or [""])[0][:80], year("from"), year("to"))
        except (BrokenPipeError, ConnectionResetError):
            pass                                                  # the reader pressed Stop or left the page
        except Exception as ex:
            try:
                self.send({"type": "error", "text": "Something went wrong answering that (%s)." % type(ex).__name__})
            except Exception:
                pass

    def answer(self, q, use_kiwix, shelf, item="", y0=None, y1=None):
        terms = keywords(q)
        if not terms:
            return self.send({"type": "error", "text": "Ask a question with a few real words in it."})
        if not BUSY.acquire(blocking=False):
            return self.send({"type": "busy", "text": "Another question is being answered right now. "
                                                      "Try again in a minute."})
        try:
            t0 = time.time()
            self.send({"type": "stage", "text": "Searching the library for: " + ", ".join(terms)})
            kx = {}
            th = None
            if use_kiwix:
                th = threading.Thread(target=lambda: kx.update(v=kiwix_passages(terms)), daemon=True)
                th.start()
            pdf, how = pdf_passages(terms, shelf, item, y0, y1)
            if th:
                th.join(25)
            kiw = kx.get("v") or []
            sources = []                                          # alternate so both kinds make the cut
            for i in range(max(len(pdf), len(kiw))):
                sources += pdf[i:i + 1] + kiw[i:i + 1]
            sources = sources[:N_PDF + N_KIWIX]
            found = round(time.time() - t0, 1)
            self.send({"type": "sources", "terms": terms, "matched": how, "took": found,
                       "sources": [{k: s[k] for k in ("kind", "title", "where", "collection", "year", "href", "text")}
                                   for s in sources]})
            if not sources:
                return self.send({"type": "done", "none": True, "text": "Nothing in the library matched those words, "
                                  "so there is nothing to answer from. Try other words for the same thing, or use "
                                  "Advanced search."})
            s = pick()
            if not s:
                return self.send({"type": "done", "nomodel": True, "text": "The passages are below, but the language "
                                  "model isn't running, so no answer was written."})
            t1, timings, sent = time.time(), {}, False
            tries = [s] + [x for x in servers() if x[0] != s[0] and healthy(x[0], 2)][:1]
            for n, (url, machine, model) in enumerate(tries):
                if machine and machine != FALLBACK_NAME:
                    msg = "Reading %d passages and writing an answer on the %s…" % (len(sources), machine)
                elif machine and len(servers()) > 1:
                    msg = ("Reading %d passages and writing an answer on the %s (the faster computer isn't answering, "
                           "so the first words take a while)…" % (len(sources), machine))
                else:
                    msg = ("Reading %d passages and writing an answer (the first words take "
                           "a little while on this computer)…" % len(sources))
                self.send({"type": "stage", "text": msg})
                try:
                    for piece in generate(prompt(q, sources), url):
                        if isinstance(piece, dict):
                            timings = piece["timings"]
                        else:
                            sent = True
                            self.send({"type": "t", "t": piece})
                    break
                except Exception:
                    if self.gone or sent or n == len(tries) - 1:
                        raise                                     # failed mid-answer, or nothing left to try
                    t1 = time.time()                              # failed before the first word: try the next one
            self.send({"type": "done", "model": model, "machine": machine, "search_s": found,
                       "answer_s": round(time.time() - t1, 1),
                       "read_tps": round(timings.get("prompt_per_second") or 0, 1),
                       "write_tps": round(timings.get("predicted_per_second") or 0, 1)})
        finally:
            BUSY.release()

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    print("ask on 127.0.0.1:%d, models %s, index %s" % (PORT, " then ".join("%s at %s" % (label(s), s[0])
          for s in servers()), DB), flush=True)
    srv.serve_forever()
