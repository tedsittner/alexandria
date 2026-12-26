#!/usr/bin/env bash
# Let the Pi finish starting even when the library partition won't mount (audit 13 Nov 2026, R4). Runs ON THE PI.
#   bash ~/fstab-nofail.sh           show the /srv/library line and what it would become; changes nothing
#   bash ~/fstab-nofail.sh --apply   make the change (the old file is kept as /etc/fstab.before-nofail)
# Why: without 'nofail', a library filesystem that can't be mounted (say after a hard power cut) stops the Pi in
# emergency mode: no network, no SSH, and the box has no screen. With it the Pi starts, SSH works, and the
# library services simply wait (each has RequiresMountsFor=/srv/library), so the drive can be checked from WSL.
set -euo pipefail
FSTAB=/etc/fstab
line=$(awk '$2 == "/srv/library" && $1 !~ /^#/' "$FSTAB")
[ -n "$line" ] || { echo "STOP: no /srv/library line in $FSTAB"; exit 1; }
[ "$(printf '%s\n' "$line" | wc -l)" = 1 ] || { echo "STOP: more than one /srv/library line in $FSTAB; fix by hand"; exit 1; }
opts=$(printf '%s\n' "$line" | awk '{print $4}')
echo "now:    $line"
case ",$opts," in
    *,nofail,*) echo "Already has nofail; nothing to do."; exit 0 ;;
esac
newopts="$opts,nofail,x-systemd.device-timeout=30s"
new=$(printf '%s\n' "$line" | awk -v o="$newopts" '{$4 = o; print}' OFS='  ')
echo "would be: $new"
if [ "${1:-}" != "--apply" ]; then
    echo "Nothing changed. Run again with --apply to make the change."
else
    sudo cp -p "$FSTAB" /etc/fstab.before-nofail
    tmp=$(mktemp)
    awk -v o="$newopts" '$2 == "/srv/library" && $1 !~ /^#/ {$4 = o; print $1 "  " $2 "  " $3 "  " $4 "  " $5 "  " $6; next} {print}' "$FSTAB" > "$tmp"
    if sudo findmnt --verify --tab-file "$tmp" >/dev/null 2>&1; then
        sudo install -o root -g root -m 644 "$tmp" "$FSTAB"
        sudo systemctl daemon-reload
        echo "Done. The line is now:"; awk '$2 == "/srv/library"' "$FSTAB"
        echo "It takes effect at the next start. To undo: sudo cp -p /etc/fstab.before-nofail /etc/fstab"
    else
        echo "STOP: the new file didn't pass 'findmnt --verify'; nothing changed."
        sudo findmnt --verify --tab-file "$tmp" || true
    fi
    rm -f "$tmp"
fi
