#!/usr/bin/env python3
"""Alexandria -- Hesperian collector.

Hesperian publishes its health guides as free per-section PDFs rather than
one file per book, under version-dated folders (en_wtnd_2025/) that change
whenever a title is revised. So there is no stable URL list to put in
sources.psv: this reads the index page and follows what it finds.

  hesperian.py --list                        show the books on offer
  hesperian.py --out DIR                     fetch every book
  hesperian.py --out DIR --books wtnd,dent   fetch only these
  hesperian.py --out DIR --merge             also join each book into one PDF

Re-runnable: a section already on disk at the right size is skipped, so an
interrupted run resumes.

On --merge: the sections are Hesperian's free downloads and joining your own
copies is a local convenience, but they also sell the combined PDF, and they
are a nonprofit whose purpose is getting this material to people who need
it. Worth buying if the book earns its place on the shelf.
"""

import argparse
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

INDEX = "https://languages.hesperian.org/pages/en/pdf.html"
PDF_HOST_PATH = "/wp-content/uploads/pdf/"
UA = "alexandria-acquire/1.0 (offline library; contact via github)"
TIMEOUT = 120
PAUSE = 0.4           # be a polite guest on a nonprofit's server


class IndexParser(HTMLParser):
    """Collect PDF links, attributed to the heading above them.

    The page is headings followed by bulleted lists, so tracking the last
    heading seen is enough to say which book a link belongs to.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.heading = None
        self._in_heading = False
        self._buf = []
        self.links = []          # (book_title, url)

    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4"):
            self._in_heading = True
            self._buf = []
        elif tag == "a":
            href = dict(attrs).get("href", "")
            if href.lower().endswith(".pdf") and PDF_HOST_PATH in href:
                self.links.append((self.heading, href))

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4") and self._in_heading:
            self._in_heading = False
            text = " ".join("".join(self._buf).split())
            if text:
                self.heading = text

    def handle_data(self, data):
        if self._in_heading:
            self._buf.append(data)


class Permanent(Exception):
    """The server answered, and the answer is that this file is not there."""


def fetch(url, binary=False, retries=4):
    """Fetch with backoff on transient failures.

    Hesperian sits behind Cloudflare, which returns 521 (origin down) and
    522 (origin timed out) under load. Those clear on their own, so they are
    worth waiting out; a 404 never is, and retrying it just wastes the
    server's time and yours.
    """
    delays = [2, 6, 15, 40]
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 403, 410):
                raise Permanent(f"HTTP {exc.code}") from exc
            last = f"HTTP {exc.code}"
        except (urllib.error.URLError, OSError) as exc:
            last = str(getattr(exc, "reason", exc))
        if attempt < retries:
            wait = delays[min(attempt, len(delays) - 1)]
            print(f"      {last} -- retrying in {wait}s", flush=True)
            time.sleep(wait)
    raise OSError(f"{last} after {retries + 1} attempts")


def slug(text):
    """A short, stable folder name from a book title."""
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:60] or "untitled"


def folder_of(url):
    """The version-dated folder a section lives in: en_wtnd_2025."""
    parts = urllib.parse.urlparse(url).path.split("/")
    return parts[-2] if len(parts) >= 2 else ""


def short_key(url):
    """The book's short code, for --books: 'wtnd' from en_wtnd_2025."""
    m = re.match(r"^[a-z]{2}_(.+?)_\d{4}$", folder_of(url))
    return m.group(1) if m else folder_of(url)


def section_order(url):
    """Front matter first, then numbered chapters, then the rest.

    Plain alphabetical sorting puts '_01' before '_fm', which would open
    every merged book on chapter one.
    """
    name = os.path.basename(urllib.parse.urlparse(url).path)
    stem = os.path.splitext(name)[0]
    tail = stem.rsplit("_", 1)[-1].lower()
    if tail in ("fm", "toc", "tocd", "title", "cover"):
        return (0, 0, tail)
    if tail.isdigit():
        return (1, int(tail), "")
    return (2, 0, tail)


def discover():
    """Read the index and group section URLs by book."""
    try:
        html = fetch(INDEX)
    except (urllib.error.URLError, OSError) as exc:
        print(f"could not read the index page: {exc}", file=sys.stderr)
        return None

    p = IndexParser()
    p.feed(html)
    if not p.links:
        print("no PDF links found -- the page structure has probably changed.",
              file=sys.stderr)
        print(f"Check {INDEX} by hand.", file=sys.stderr)
        return None

    books = {}
    for heading, url in p.links:
        url = urllib.parse.urljoin(INDEX, url)
        key = short_key(url)
        b = books.setdefault(key, {"title": heading or folder_of(url),
                                   "folder": folder_of(url), "urls": []})
        if url not in b["urls"]:
            b["urls"].append(url)
        # A later heading is usually the better title: the first link of a
        # book sometimes appears before its own heading is closed.
        if heading and not b["title"]:
            b["title"] = heading

    for b in books.values():
        b["urls"].sort(key=section_order)
    return books


def download(url, dest):
    """Fetch one section unless an apparently complete copy is already there."""
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return "skip"
    tmp = dest + ".part"
    try:
        data = fetch(url, binary=True)
    except Permanent as exc:
        return f"gone: {exc}"
    except (urllib.error.URLError, OSError) as exc:
        return f"fail: {exc}"
    if not data.startswith(b"%PDF"):
        return "fail: not a PDF (probably an error page)"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dest)
    return "ok"


def merge(files, out_path):
    """Join sections with pdfunite, which keeps the pages as they are."""
    if not files:
        return False, "nothing to merge"
    if len(files) == 1:
        return False, "only one section"
    tool = None
    for cand in ("pdfunite", "qpdf"):
        try:
            subprocess.run([cand, "--version"], capture_output=True, timeout=10)
            tool = cand
            break
        except (OSError, subprocess.SubprocessError):
            continue
    if not tool:
        return False, "install poppler-utils for pdfunite"

    cmd = ([tool] + files + [out_path] if tool == "pdfunite"
           else [tool, "--empty", "--pages"] + files + ["--", out_path])
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=600)
    except subprocess.SubprocessError as exc:
        return False, str(exc)
    if r.returncode != 0 or not os.path.exists(out_path):
        return False, (r.stderr or b"").decode("utf-8", "replace").strip()[:120]

    # Confirm the result actually opens, and say how long it is: a merge that
    # exits 0 but produces an unreadable file would otherwise go unnoticed
    # until someone needed the book.
    pages = ""
    try:
        info = subprocess.run(["pdfinfo", out_path], capture_output=True,
                              timeout=60)
        m = re.search(rb"^Pages:\s+(\d+)", info.stdout, re.M)
        if info.returncode != 0:
            return False, "merged file will not open"
        if m:
            pages = f", {int(m.group(1))} pages"
    except (OSError, subprocess.SubprocessError):
        pass
    return True, f"{len(files)} sections{pages}"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="directory to write books into")
    ap.add_argument("--books", help="comma-separated short codes, e.g. wtnd,dent")
    ap.add_argument("--merge", action="store_true",
                    help="also join each book's sections into one PDF")
    ap.add_argument("--list", action="store_true", dest="just_list")
    args = ap.parse_args()

    books = discover()
    if books is None:
        return 4

    if args.just_list:
        print(f"{len(books)} books on the index page:\n")
        for key, b in sorted(books.items()):
            print(f"  {key:<10} {len(b['urls']):>3} sections   {b['title'][:52]}")
        print("\nFetch all:        --out DIR")
        print("Fetch some:       --out DIR --books wtnd,dent")
        return 0

    if not args.out:
        ap.error("--out is required unless you pass --list")

    wanted = set(x.strip() for x in args.books.split(",")) if args.books else None
    if wanted:
        missing = wanted - set(books)
        if missing:
            print(f"unknown book codes: {sorted(missing)}", file=sys.stderr)
            print(f"known: {sorted(books)}", file=sys.stderr)
            return 3
        books = {k: v for k, v in books.items() if k in wanted}

    total_ok = total_skip = total_fail = 0
    gone = []
    for key, b in sorted(books.items()):
        folder = os.path.join(args.out, slug(b["title"]))
        os.makedirs(folder, exist_ok=True)
        print(f"\n{b['title']}  ({len(b['urls'])} sections)")

        got = []
        for url in b["urls"]:
            name = os.path.basename(urllib.parse.urlparse(url).path)
            dest = os.path.join(folder, name)
            result = download(url, dest)
            if result == "ok":
                total_ok += 1
                got.append(dest)
                print(f"    {name}")
                time.sleep(PAUSE)
            elif result == "skip":
                total_skip += 1
                got.append(dest)
            elif result.startswith("gone:"):
                # Hesperian links it but does not serve it. Nothing to retry.
                gone.append(f"{b['title']}: {name}")
                print(f"    {name}  not published ({result[6:]})")
            else:
                total_fail += 1
                print(f"    {name}  {result}")

        if args.merge and got:
            out_pdf = os.path.join(args.out, slug(b["title"]) + ".pdf")
            ok, detail = merge(got, out_pdf)
            print(f"    -> {os.path.basename(out_pdf)} ({detail})" if ok
                  else f"    merge skipped: {detail}")

    print(f"\n{total_ok} fetched, {total_skip} already present, "
          f"{total_fail} failed, {len(gone)} not published")
    if gone:
        print("\nLinked on the index but not served -- dead links on their")
        print("site, not something a re-run will fix:")
        for g in gone:
            print(f"  {g}")
    if total_fail:
        print("\nRe-run to retry the failures; everything already there is "
              "skipped.")
    print("\nHesperian is a nonprofit and sells the combined PDFs. If a title")
    print("earns a place on the shelf, buying it is how they keep publishing.")
    # Dead links upstream are not this run's failure, so they do not make
    # `make hesperian` report an error every time.
    return 1 if total_fail else 0


if __name__ == "__main__":
    sys.exit(main())
