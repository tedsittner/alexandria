# Alexandria — acquire stage

Stage 1 of the ingest pipeline: pull source material onto the Windows box.
Nothing here touches the Pi, and nothing here processes content.

## Where to run it

WSL2 on the Windows 11 machine. Put this folder on a path with room for the
whole haul, and prefer a native Linux path over `/mnt/c/...` — the Windows
filesystem bridge is slow enough to matter across a terabyte.

```bash
sudo apt install aria2 python3 curl   # or: make deps
chmod +x bin/*.sh bin/*.py
make resolve                          # see what it would fetch, download nothing
make acquire                          # go
```

Point it somewhere else with `ALEXANDRIA_STAGING=/mnt/d/alexandria make acquire`.

## How it behaves

- **Resumable.** Interrupt it whenever. Finished files are recorded in
  `staging/manifest.tsv` and skipped; partial files resume where they stopped.
- **Self-updating.** Kiwix filenames carry a build date, so hardcoded URLs rot
  within a month. Every `kiwix` entry is resolved against the live catalog at
  run time, which is also how you refresh content later: re-run and it picks up
  whatever is current.
- **Checksummed, if aria2 is installed.** Kiwix publishes `.meta4` metalinks
  carrying mirrors and a hash; aria2c verifies against it automatically. The
  curl fallback does not, so install aria2.
- **Honest about failure.** An unreachable catalog aborts the run instead of
  marking every source broken.

## Editing sources

`sources.psv`, pipe-delimited, `#` comments. Three kinds:

| kind | locator | behavior |
|---|---|---|
| `kiwix` | book name | resolved via catalog, always current |
| `url` | direct URL | fetched as-is |
| `manual` | a page to visit | printed as a to-do, never fetched |

Unsure of a Kiwix name? Pass a prefix — a unique one resolves with a note, an
ambiguous one prints the candidates so you can pick.

The `zimgit-*` entries are community-maintained packs covering water, austere
medicine and post-disaster skills. They're the highest-value-per-gigabyte
content on this list, but their names are less stable than the Wikimedia ones,
so confirm they resolve on the first `make resolve`.

## Sizing before you commit

`make resolve` prints every file's size without downloading anything. Do that
first and add it up against your 2 TB. The big lever is Wikipedia: `_nopic`
gives you complete article text at a fraction of `_maxi`, which carries the
images. This manifest defaults to `_nopic`; change it if the pictures earn
their space to you.

## What it deliberately does not do

- No processing, conversion, OCR or indexing — that's stage 2 onward.
- No writing to the Pi. Acquire fills a staging tree; publishing is the last
  stage and is a separate, atomic step.
- No deleting. It only ever adds.

## Manual sources

Three things resist automation and are flagged rather than faked:

- **USGS topo quads** — selection is inherently a judgment call. Grab the
  7.5-minute GeoPDFs for the areas you name from topoView.
- **NOAA charts** — Puget Sound RNC/ENC.
- **Military field manuals** — the archive collections are mostly noise;
  picking a dozen good ones by hand beats mirroring thousands.

Drop whatever you collect into `staging/<category>/` and stage 2 will find it.
