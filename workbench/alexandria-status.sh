#!/usr/bin/env bash
# One-screen status of everything Alexandria has running on the workbench.
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"; : "${ALX_WIN_HOME:=$HOME}"
STG=$ALX_STAGING
hr(){ printf '\n== %s\n' "$1"; }
running(){ pgrep -f "$1" >/dev/null && echo "RUNNING" || echo "not running"; }
gb(){ du -sh "$1" 2>/dev/null | cut -f1; }

echo "Alexandria status - $(date '+%a %H:%M')"

hr "Pipeline downloads (make acquire)"
st=$(running 'acquire[.]sh'); echo "state:    $st"
if [ "$st" = RUNNING ]; then
  LOGF=$(ls -t $STG/acquire-batch*.out 2>/dev/null | head -1)
  echo "current:  $(grep ' GET ' $STG/acquire.log | tail -1 | sed 's/^.*GET *//')"
  echo "progress: $(grep -oE '[0-9.]+[KMG]iB/[0-9.]+[KMG]iB\([0-9]+%\)' "$LOGF" | tail -1)"
fi
echo "last run: $(grep -- '----' $STG/acquire.log | tail -1 | sed 's/^[^ ]* *---- *//')"

hr "Survivor Library"
SV=$STG/survivor
echo "state:    $(running 'aria2c -i .*survivor')"
fin=$(( $(find $SV -name '*.pdf' | wc -l) - $(find $SV -name '*.pdf.aria2' | wc -l) ))
tot=$(wc -l < $SV/urls.txt)
echo "finished: $fin of $tot PDFs ($(( fin * 100 / tot ))%), $(gb $SV)"

hr "US Army manuals (Internet Archive)"
AM=$STG/repair/army-manuals
echo "state:    $(running 'ia download')"
echo "finished: $(find $AM -name '*.pdf' 2>/dev/null | wc -l) of ~3,360 PDFs, $(gb $AM)"
grep -q '=== army manuals done' $STG/army-download.out 2>/dev/null && echo "          (run complete)"

hr "Imagery"
ls $STG/maps/naip/*.pmtiles 2>/dev/null | xargs -r -n1 du -h | sed "s|$ALX_STAGING/maps/naip/||; s/^/          /"
pgrep -f 'rm -rf local tiles' >/dev/null && echo "cleanup:  still deleting intermediates"

hr "Machine"
read -r a b c _ < /proc/loadavg; echo "load:     $a $b $c  ($(nproc) cores)"
free -h | awk 'NR==2{print "memory:   "$3" used of "$2", "$7" available"}'
df -h $ALX_WORKBENCH | awk 'NR==2{print "workbench: "$4" free of "$2" ("$5" used)"}'
IF=$(ip route 2>/dev/null | awk '/default/{print $5; exit}')
if [ -n "$IF" ]; then
  r1=$(cat /sys/class/net/$IF/statistics/rx_bytes); sleep 3
  r2=$(cat /sys/class/net/$IF/statistics/rx_bytes)
  echo "network:  $(( (r2-r1)/3/1048576 )) MiB/s in"
fi
