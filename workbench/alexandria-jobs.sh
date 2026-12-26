#!/bin/bash
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"; : "${ALX_WIN_HOME:=$HOME}"
S=$ALX_STAGING
run(){ pgrep -f "$1" >/dev/null && echo running || echo "not running"; }

echo; echo "== Checksum manifest"
echo "state:    $(run 'xargs -0 sha256sum')"
[ -f $S/MANIFEST.sha256 ] && echo "covers:   $(wc -l < $S/MANIFEST.sha256) files"
grep -h '===' $S/manifest.out 2>/dev/null | tail -1 | sed 's/^/          /'

echo; echo "== WA law (RCW + WAC)"
W=$S/reference/wa-law
echo "state:    $(run 'lawfilesext.leg.wa.gov')"
echo "fetched:  RCW $(find $W/RCWPDF -name '*.pdf' 2>/dev/null | wc -l) chapters, WAC $(find $W/WACPDF -name '*.pdf' 2>/dev/null | wc -l) chapters, $(du -sh $W 2>/dev/null | cut -f1)"

echo; echo "== PNW pest, disease and weed handbooks"
P=$S/reference/pnwhandbooks
echo "state:    $(run 'pnwhandbooks.org')"
echo "fetched:  $(find $P -name '*.html' 2>/dev/null | wc -l) pages, $(find $P -type f 2>/dev/null | wc -l) files in all, $(du -sh $P 2>/dev/null | cut -f1)"

echo; echo "== WSU Extension historical archive"
R=$S/reference/wsu-extension
total=$(awk -F'\t' '$3!=""{n+=split($3,a," ")}END{print n}' $R/rex-records.tsv 2>/dev/null)
echo "state:    $(run 'wsu-rex-fetch')"
echo "fetched:  $(find $R/historical -name '*.pdf' 2>/dev/null | wc -l) of ${total:-?} PDFs, $(du -sh $R/historical 2>/dev/null | cut -f1)"
echo "failed:   $(grep -cE '^(FAIL|NOTPDF)' $R/rex-fetch.out 2>/dev/null)"
grep -h '=== done' $R/rex-fetch.out 2>/dev/null | tail -1 | sed 's/^/          /'
