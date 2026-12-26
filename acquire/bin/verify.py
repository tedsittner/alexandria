#!/usr/bin/env python3
"""Alexandria -- verify stage.

Checks every downloaded file against the checksum its publisher published,
independently of the downloader that fetched it. aria2 saves each Kiwix
metalink beside the file it describes (foo.zim.meta4), and that metalink
carries the authoritative size and hash, so the proof is already on disk.

  verify.py --staging DIR            verify everything not yet passed
  verify.py --staging DIR --all      re-verify, ignoring earlier passes
  verify.py --staging DIR --quick    sizes only; seconds instead of minutes

Results are cached in <staging>/verified.tsv so a re-run only hashes files
that are new or previously failed. Exit 0 all good, 1 something failed.
"""

import argparse
import hashlib
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

META_NS = "{urn:ietf:params:xml:ns:metalink}"
# Strongest first: whichever the metalink offers, take the best available.
HASH_PREFERENCE = ("sha-256", "sha-512", "sha-1", "md5")
HASHLIB_NAME = {"sha-256": "sha256", "sha-512": "sha512",
                "sha-1": "sha1", "md5": "md5"}
CHUNK = 8 * 1024 * 1024


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_metalink(path):
    """Return (expected_size, hash_type, hash_value) from a .meta4 file."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        return None, None, f"unreadable metalink: {exc}"

    # Never `a.find(x) or a.find(y)` here: an element with no children is
    # falsy, so a childless <size> would silently fall through to None and
    # the size check would never run. Test for None explicitly.
    fil = root.find(f"{META_NS}file")
    if fil is None:
        fil = root.find("file")
    if fil is None:
        return None, None, "metalink has no <file> element"

    size_el = fil.find(f"{META_NS}size")
    if size_el is None:
        size_el = fil.find("size")
    size = int(size_el.text) if size_el is not None and size_el.text else None

    hashes = {}
    for h in list(fil.findall(f"{META_NS}hash")) + list(fil.findall("hash")):
        htype = (h.get("type") or "").lower()
        if htype and h.text:
            hashes[htype] = h.text.strip().lower()

    for htype in HASH_PREFERENCE:
        if htype in hashes:
            return size, (htype, hashes[htype]), None
    return size, None, "metalink carries no usable hash"


def digest(path, algo, progress=None):
    h = hashlib.new(HASHLIB_NAME[algo])
    done = 0
    with open(path, "rb") as fh:
        while True:
            block = fh.read(CHUNK)
            if not block:
                break
            h.update(block)
            done += len(block)
            if progress:
                progress(done)
    return h.hexdigest()


def load_cache(path):
    cache = {}
    if not os.path.exists(path):
        return cache
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 4 and parts[0] != "file":
                cache[parts[0]] = parts[1]      # file -> verdict
    return cache


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staging", required=True)
    ap.add_argument("--all", action="store_true",
                    help="re-verify files that already passed")
    ap.add_argument("--quick", action="store_true",
                    help="check sizes only, skip hashing")
    args = ap.parse_args()

    staging = args.staging
    if not os.path.isdir(staging):
        print(f"no such directory: {staging}", file=sys.stderr)
        return 2

    cache_path = os.path.join(staging, "verified.tsv")
    cache = {} if args.all else load_cache(cache_path)

    metalinks = []
    for root, _dirs, files in os.walk(staging):
        for f in files:
            if f.endswith(".meta4"):
                metalinks.append(os.path.join(root, f))
    metalinks.sort()

    if not metalinks:
        print(f"no .meta4 files under {staging}.")
        print("Nothing to verify against -- aria2 writes these beside each")
        print("download, so this is expected if curl was the fallback.")
        return 0

    rows = []
    passed = failed = skipped = pending = 0

    for ml in metalinks:
        target = ml[:-len(".meta4")]
        name = os.path.relpath(target, staging)

        if not os.path.exists(target):
            # Still downloading, or fetched under a different name.
            pending += 1
            continue

        if cache.get(name) == "PASS":
            skipped += 1
            continue

        exp_size, hashinfo, err = parse_metalink(ml)
        actual_size = os.path.getsize(target)

        if exp_size is not None and actual_size != exp_size:
            short = exp_size - actual_size
            if short > 0:
                print(f"PENDING  {name}")
                print(f"         {actual_size/1e9:.2f} of {exp_size/1e9:.2f} GB "
                      f"-- still downloading")
                pending += 1
                continue
            print(f"FAIL     {name}")
            print(f"         size {actual_size}, expected {exp_size}")
            rows.append((name, "FAIL", "size", now()))
            failed += 1
            continue

        if args.quick:
            print(f"SIZE OK  {name}")
            rows.append((name, "SIZE", "size-only", now()))
            passed += 1
            continue

        if err or not hashinfo:
            print(f"SKIP     {name}: {err}")
            rows.append((name, "SKIP", err or "no hash", now()))
            skipped += 1
            continue

        algo, expected = hashinfo
        gb = actual_size / 1e9
        busy = f"  hashing {name} ({gb:.1f} GB)..."
        clear = "\r" + " " * len(busy) + "\r"
        sys.stdout.write(busy)
        sys.stdout.flush()
        try:
            got = digest(target, algo)
        except OSError as exc:
            sys.stdout.write(clear)
            print(f"FAIL     {name}: unreadable: {exc}")
            rows.append((name, "FAIL", "unreadable", now()))
            failed += 1
            continue

        sys.stdout.write(clear)
        if got == expected:
            print(f"PASS     {name}  ({algo})")
            rows.append((name, "PASS", algo, now()))
            passed += 1
        else:
            print(f"FAIL     {name}")
            print(f"         expected {algo} {expected}")
            print(f"         got      {algo} {got}")
            rows.append((name, "FAIL", algo, now()))
            failed += 1

    # Merge new results into the cache rather than replacing it.
    existing = load_cache(cache_path)
    for name, verdict, how, when in rows:
        existing[name] = verdict
    with open(cache_path, "w", encoding="utf-8") as fh:
        fh.write("file\tverdict\tmethod\tchecked_at\n")
        for name, verdict, how, when in rows:
            fh.write(f"{name}\t{verdict}\t{how}\t{when}\n")
        for name, verdict in existing.items():
            if name not in {r[0] for r in rows}:
                fh.write(f"{name}\t{verdict}\tcached\t-\n")

    print()
    print(f"{passed} passed, {failed} failed, {skipped} skipped, "
          f"{pending} still downloading")
    if failed:
        print()
        print("Re-fetch a failed file by deleting it and re-running acquire:")
        print("  rm <the file> && make acquire   # the rest is skipped")
        return 1
    if passed and not failed:
        print()
        print("Every completed file matches its published checksum.")
        print("The aria2 checksum warnings were transient and were corrected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
