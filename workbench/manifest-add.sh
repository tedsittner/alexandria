#!/bin/bash
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"; : "${ALX_WIN_HOME:=$HOME}"
cd $ALX_STAGING || exit 1
M=MANIFEST.sha256
EX=(! -path './reference/pnwhandbooks/*')
[ "$1" = all ] && EX=()
cut -c67- $M | sort > /tmp/inmanifest.txt
find . -type f ! -name '*.part' ! -name '*.aria2' ! -name '*.log' ! -name '*.out' ! -name '*.sha256' ! -name '*.tmp' ! -name '*.crdownload' ! -name '*:Zone.Identifier' ! -path ./manifest.tsv ! -path ./verified.tsv "${EX[@]}" | sort > /tmp/ondisk.txt
comm -13 /tmp/inmanifest.txt /tmp/ondisk.txt > /tmp/new.txt
echo "adding $(wc -l < /tmp/new.txt) files"
tr '\n' '\0' < /tmp/new.txt | xargs -0 -r sha256sum >> $M
echo "manifest now covers $(wc -l < $M) files"
