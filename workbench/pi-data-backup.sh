#!/usr/bin/env bash
# A second copy of the data that exists only on the Pi: Mail and Calendar, weather readings, system history and
# games (audit 13 Nov 2026, R3; tracker OPS-02). Run IN WSL with the Pi on Ethernet and the workbench mounted:
#   bash workbench/pi-data-backup.sh           take a snapshot on the Pi, fetch it, check it
#   bash workbench/pi-data-backup.sh --list    the snapshots kept so far, and how old the cold-storage copy is
#   bash workbench/pi-data-backup.sh --copy-to DIR    copy every snapshot to DIR on the cold-storage drive (no Pi needed)
# Copy two (13 Nov 2026; tracker OPS-02): another drive kept in cold storage, refreshed every six months.
# --copy-to adds the snapshots that drive doesn't have yet, checks each against SHA256SUMS, never removes or
# replaces a file there, and notes the date here so --list can say when six months have passed.
# Each run adds one dated file to $ALX_WORKBENCH/backups/pi-data/ and never removes an older one (the list shows
# their sizes; clearing old ones out is a separate step, by hand). sudo on the Pi asks for its password.
# The snapshots hold the household's messages unencrypted: keep that folder as private as the Pi itself.
# Restoring is by hand for now: stop the service, put its files back from the tar, start it (docs/audit-2026-11-13.md).
set -uo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) && eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_PI_USER:=$(id -un)}"; : "${ALX_MDNS_NAME:=alexandria.local}"; : "${ALX_PI_HOSTKEY_ALIAS:=alexandria}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SNAP="$HERE/../pi/setup/data-snapshot.py"
KEEP="$ALX_WORKBENCH/backups/pi-data"
SSH=(ssh -o "HostKeyAlias=$ALX_PI_HOSTKEY_ALIAS" -o ServerAliveInterval=30)

list() {
    if [ -d "$KEEP" ] && ls "$KEEP"/pi-data-*.tar >/dev/null 2>&1; then
        ls -lh "$KEEP"/pi-data-*.tar | awk '{print "  " $5 "\t" $9}'
        echo "  $(ls "$KEEP"/pi-data-*.tar | wc -l) snapshot(s), $(du -sh "$KEEP" | cut -f1) in $KEEP"
    else
        echo "  no snapshots yet in $KEEP"
    fi
    if [ -f "$KEEP/COLD-COPY.txt" ]; then
        last=$(tail -1 "$KEEP/COLD-COPY.txt")
        when=${last%% *}
        days=$(( ( $(date +%s) - $(date -d "$when" +%s) ) / 86400 ))
        echo "  cold-storage copy: $last ($days days ago)"
        [ "$days" -gt 183 ] && echo "  REMINDER: the cold-storage copy is more than six months old. Attach that drive and run --copy-to."
    else
        echo "  cold-storage copy: none recorded yet (attach that drive, then: bash workbench/pi-data-backup.sh --copy-to DIR)"
    fi
    return 0
}

copy_to() {      # $1 = a folder on the cold-storage drive
    local dest="$1" n=0 bad=0 f b want got
    [ -d "$dest" ] || { echo "STOP: $dest is not a folder that exists (is the cold-storage drive attached and mounted?)"; return 1; }
    ls "$KEEP"/pi-data-*.tar >/dev/null 2>&1 || { echo "STOP: no snapshots in $KEEP yet; run this without options first"; return 1; }
    mkdir -p "$dest/pi-data" && chmod 700 "$dest/pi-data" || { echo "STOP: can't write to $dest"; return 1; }
    for f in "$KEEP"/pi-data-*.tar; do
        b=$(basename "$f")
        want=$(grep "  $b\$" "$KEEP/SHA256SUMS" 2>/dev/null | tail -1 | cut -d' ' -f1)
        [ -n "$want" ] || want=$(sha256sum "$f" | cut -d' ' -f1)
        if [ ! -e "$dest/pi-data/$b" ]; then
            cp -p "$f" "$dest/pi-data/$b.part" && mv -n "$dest/pi-data/$b.part" "$dest/pi-data/$b" && n=$((n + 1))
        fi
        got=$(sha256sum "$dest/pi-data/$b" 2>/dev/null | cut -d' ' -f1)
        if [ "$got" = "$want" ]; then echo "  ok     $b"; else echo "  WRONG  $b (the copy on $dest doesn't match; it was left as it is)"; bad=$((bad + 1)); fi
    done
    [ -f "$KEEP/SHA256SUMS" ] && cp -p "$KEEP/SHA256SUMS" "$dest/pi-data/SHA256SUMS"
    sync
    if [ "$bad" = 0 ]; then
        echo "$(date +%Y-%m-%d) $(ls "$KEEP"/pi-data-*.tar | wc -l) snapshot(s) on $dest/pi-data, newest $(ls "$KEEP"/pi-data-*.tar | tail -1 | xargs basename)" >> "$KEEP/COLD-COPY.txt"
        echo "== done: $n new snapshot(s) copied, all $(ls "$KEEP"/pi-data-*.tar | wc -l) checked on $dest/pi-data. Next refresh is due in six months."
    else
        echo "== $bad snapshot(s) on $dest/pi-data did not check out; nothing was recorded. Look at them before trusting that drive."
        return 1
    fi
}

if [ "${1:-}" = "--list" ]; then
    list
elif [ "${1:-}" = "--copy-to" ]; then
    if [ -z "${2:-}" ]; then echo "Use: bash workbench/pi-data-backup.sh --copy-to DIR   (a folder on the cold-storage drive)"
    elif ! mountpoint -q "$ALX_WORKBENCH"; then echo "STOP: $ALX_WORKBENCH is not mounted; nothing done"
    else copy_to "$2"; fi
elif ! mountpoint -q "$ALX_WORKBENCH"; then
    echo "STOP: $ALX_WORKBENCH is not mounted (see the Workbench Drive Runbook); nothing done"
elif [ ! -f "$SNAP" ]; then
    echo "STOP: $SNAP is missing; run this from the repo"
else
    PI=$(powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('$ALX_MDNS_NAME') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" 2>/dev/null | tr -d '\r')
    if [ -z "$PI" ]; then
        echo "STOP: can't find $ALX_MDNS_NAME - is the Pi on Ethernet? (If WSL printed an error, just run this again.)"
    else
        stamp=$(date +%Y-%m-%d-%H%M)
        new="$KEEP/pi-data-$stamp.tar"
        mkdir -p "$KEEP" && chmod 700 "$KEEP"
        echo "== 1. snapshot on the Pi ($PI)"
        scp -q -o "HostKeyAlias=$ALX_PI_HOSTKEY_ALIAS" "$SNAP" "$ALX_PI_USER@$PI:data-snapshot.py" \
            && "${SSH[@]}" -t "$ALX_PI_USER@$PI" "sudo python3 ~/data-snapshot.py"
        rc=$?
        if [ $rc -ne 0 ]; then
            echo "STOP: the snapshot on the Pi did not finish cleanly (see above); nothing was fetched"
        else
            echo "== 2. fetch it"
            if rsync -a --partial --info=stats1 -e "${SSH[*]}" "$ALX_PI_USER@$PI:alx-data-backup/pi-data-latest.tar" "$new.part" | tail -2; then
                echo "== 3. check it"
                here=$(sha256sum "$new.part" | cut -d' ' -f1)
                there=$("${SSH[@]}" "$ALX_PI_USER@$PI" "sha256sum ~/alx-data-backup/pi-data-latest.tar" | cut -d' ' -f1)
                if [ -n "$here" ] && [ "$here" = "$there" ] && python3 - "$new.part" <<'PY'
import sqlite3, sys, tarfile, tempfile, os
bad = 0
with tarfile.open(sys.argv[1]) as t, tempfile.TemporaryDirectory() as d:
    names = t.getnames()
    for line in t.extractfile("SNAPSHOT.txt").read().decode().rstrip().splitlines():
        print("  " + line)
    for n in names:
        if n.endswith(".sqlite"):
            p = os.path.join(d, "x.sqlite")
            with open(p, "wb") as f:
                f.write(t.extractfile(n).read())
            c = sqlite3.connect(p)
            ok = c.execute("PRAGMA integrity_check").fetchone()[0]
            rows = sum(c.execute('SELECT COUNT(*) FROM "%s"' % r[0]).fetchone()[0]
                       for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
            c.close()
            print("  %-28s %s, %d rows" % (n, "opens and checks out" if ok == "ok" else "WRONG: " + ok, rows))
            bad += ok != "ok"
sys.exit(1 if bad else 0)
PY
                then
                    mv "$new.part" "$new" && chmod 600 "$new"
                    echo "$here  $(basename "$new")" >> "$KEEP/SHA256SUMS"
                    echo "== done: $new (same checksum as on the Pi)"
                    list
                else
                    echo "WRONG: the fetched file doesn't match the Pi's or didn't check out; it is left as $new.part for a look"
                fi
            else
                echo "STOP: fetching the snapshot failed; run this again"
            fi
        fi
    fi
fi
