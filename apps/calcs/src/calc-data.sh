#!/bin/bash
# Fetch the small data files the new calculators need, while there is internet. Reads only from public sources;
# writes into <workbench>/work/calcdata and copies it to <delivery folder>/probe/calcdata for checking.
# The two places are ALX_HOME_A_* and ALX_HOME_B_* in site.local.env.
#   bash calc-data.sh
#   tides     NOAA CO-OPS harmonic constants, datums and 2 weeks of NOAA's own high/low predictions (to check ours)
#   magnetic  World Magnetic Model 2025 coefficients (NOAA NCEI)
#   frost     NOAA 1991-2020 climate normals for the stations nearest each property
#   sun       NREL/NLR PVWatts monthly solar output for each property (public DEMO_KEY)
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
_alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read (run this from the Alexandria repo)"; exit 1; }
eval "$_alx"
slug() { printf '%s' "$1" | tr 'A-Z' 'a-z' | sed -E 's/[^a-z0-9]+/-/g; s/^-+|-+$//g'; }
A=$(slug "$ALX_HOME_A_NAME"); B=$(slug "$ALX_HOME_B_NAME")
W=$ALX_WORKBENCH/work/calcdata
P="$ALX_DELIVERY/probe/calcdata"
UA="Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
if [ ! -f "$ALX_WORKBENCH/.alexandria-workbench" ]; then echo "STOP: the workbench drive is not mounted"; exit 1; fi
mkdir -p "$W/tides" "$W/normals" "$W/sun"
get() { curl -sS -L --fail --retry 2 -m 120 -A "$UA" -o "$1" "$2" && echo "  ok   $(basename "$1") ($(stat -c %s "$1") bytes)" || echo "  FAIL $2"; sleep 1; }

echo "== tides: Puget Sound and Strait stations (harmonic stations only)"
API=https://api.tidesandcurrents.noaa.gov
for s in 9447130 9447659 9444900 9446484 9445958 9449880 9444090 9449424 9448794 9447773 9445719 9447814; do
  get "$W/tides/$s-station.json" "$API/mdapi/prod/webapi/stations/$s.json"
  get "$W/tides/$s-harcon.json" "$API/mdapi/prod/webapi/stations/$s/harcon.json?units=english"
  get "$W/tides/$s-datums.json" "$API/mdapi/prod/webapi/stations/$s/datums.json?units=english"
  get "$W/tides/$s-check.json" "$API/api/prod/datagetter?product=predictions&application=alexandria_library&begin_date=20261101&end_date=20261114&datum=MLLW&station=$s&time_zone=gmt&units=english&interval=hilo&format=json"
done

echo "== magnetic model"
for u in https://www.ngdc.noaa.gov/geomag/WMM/data/WMM2025/WMM2025COF.zip \
         https://www.ncei.noaa.gov/sites/default/files/2024-12/WMM2025COF.zip; do
  get "$W/WMM2025COF.zip" "$u"; [ -f "$W/WMM2025COF.zip" ] && break
done
[ -f "$W/WMM2025COF.zip" ] && (cd "$W" && unzip -o -q WMM2025COF.zip && find . -iname "*.cof" | head -3)

echo "== frost dates and rainfall: NOAA 1991-2020 normals near each property"
get "$W/normals/ghcnd-stations.txt" https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt
A="$A" B="$B" python3 - "$W" <<'EOF'
import math, os, subprocess, sys, time
W = sys.argv[1]
E = os.environ
sites = {E["A"]: (float(E["ALX_HOME_A_LAT"]), float(E["ALX_HOME_A_LON"])),
         E["B"]: (float(E["ALX_HOME_B_LAT"]), float(E["ALX_HOME_B_LON"]))}
st = []
for ln in open(os.path.join(W, "normals", "ghcnd-stations.txt"), encoding="utf-8", errors="replace"):
    if ln[:2] != "US" or ln[38:40] != "WA":
        continue
    st.append((ln[:11], float(ln[12:20]), float(ln[21:30]), float(ln[31:37]), ln[41:71].strip()))
def mi(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 3958.8*2*math.asin(math.sqrt(h))
out = open(os.path.join(W, "normals", "picked.tsv"), "w")
for name, ll in sites.items():
    near = sorted(st, key=lambda s: mi(ll, (s[1], s[2])))[:25]
    got = 0
    for sid, la, lo, el, nm in near:
        r = subprocess.run(["curl", "-sS", "-L", "--fail", "-m", "60",
             "https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/access/%s.csv" % sid], capture_output=True)
        time.sleep(1)
        body = r.stdout.decode("utf-8", "replace")
        if r.returncode or "PRBLST" not in body.upper():         # only stations with freeze-date normals
            continue
        open(os.path.join(W, "normals", "%s-annual.csv" % sid), "w").write(body)
        subprocess.run(["curl", "-sS", "-L", "--fail", "-m", "60", "-o", os.path.join(W, "normals", "%s-monthly.csv" % sid),
             "https://www.ncei.noaa.gov/data/normals-monthly/1991-2020/access/%s.csv" % sid])
        out.write("%s\t%s\t%s\t%.1f mi\t%.0f ft\t%s\n" % (name, sid, nm, mi(ll, (la, lo)), el*3.28084, "ok"))
        print("  %-10s %s %-28s %5.1f mi  %5.0f ft" % (name, sid, nm, mi(ll, (la, lo)), el*3.28084))
        got += 1
        if got >= 3:
            break
out.close()
EOF

echo "== solar output: NREL/NLR PVWatts, 1 kW array facing south at latitude tilt"
for s in "$A $ALX_HOME_A_LAT $ALX_HOME_A_LON" "$B $ALX_HOME_B_LAT $ALX_HOME_B_LON"; do
  set -- $s
  get "$W/sun/$1-pvwatts.json" "https://developer.nlr.gov/api/pvwatts/v8.json?api_key=DEMO_KEY&lat=$2&lon=$3&system_capacity=1&azimuth=180&tilt=45&array_type=1&module_type=0&losses=14&timeframe=monthly"
done

mkdir -p "$P/normals" && cp -r "$W/tides" "$W/sun" "$P/" && cp "$W"/normals/*.csv "$W"/normals/picked.tsv "$P/normals/" 2>/dev/null
find "$W" -iname "*.cof" -exec cp {} "$P/" \;
echo "== done: $(du -sh "$W" | cut -f1) in $W, copied to the probe folder"
