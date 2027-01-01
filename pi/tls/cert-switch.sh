#!/usr/bin/env bash
# alx-cert-switch — keep the library on the right certificate of its pre-made series (NET-09).
# Installed on the Pi by tls-setup.sh as /usr/local/sbin/alx-cert-switch; alx-cert.timer runs it as root a
# minute after power-on, once a day, and whenever the clock is set.
#
#   sudo alx-cert-switch            put the certificate for today's date in place, if it isn't already
#   sudo alx-cert-switch --status   show the series, which one is in use, and the Pi's date
#   sudo alx-cert-switch --no-reload   change the file only (tls-setup.sh reloads nginx itself)
#
# The series is made in WSL by tls-ca.sh: certificates of 820 days, one starting every 730 days, all for the same
# key. So each overlaps the next by 90 days, and a switch is one file swapped for another. The switch happens
# halfway through the overlap, which leaves about 45 days either way for a clock (here or on a tablet) that is off.
# The root key is never on the Pi: nothing here can make a certificate.
#
# The Pi's date decides everything. If the date is outside the whole series the clock is taken to be wrong and
# nothing is touched. A wrong date inside the series picks the wrong certificate until the clock is put right, and
# then this puts the right one back.
set -euo pipefail
export LC_ALL=C

D="${ALX_TLS_DIR:-/etc/alexandria/tls}"
NOW="${ALX_NOW:-$(date +%s)}"            # ALX_* are for the tests
SETTLE="${ALX_SETTLE:-$((45 * 86400))}"  # a certificate takes over this long after it starts

say(){ printf '%s\n' "$*"; }
die(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
day(){ date -u -d "@$1" +%Y-%m-%d; }
field(){ date -d "$(openssl x509 -in "$1" -noout "-$2" | cut -d= -f2)" +%s; }
fp(){ openssl x509 -in "$1" -noout -fingerprint -sha256; }

shopt -s nullglob
series=("$D"/series/*.crt)
(( ${#series[@]} )) || die "no certificates in $D/series (run tls-setup.sh from a new bundle)"

# The newest certificate that has settled in; before any has, the first one.
pick="${series[0]}"; best=0; first=0; last=0
for f in "${series[@]}"; do
  s=$(field "$f" startdate); e=$(field "$f" enddate)
  if (( first == 0 || s < first )); then first=$s; pick0=$f; fi
  if (( e > last )); then last=$e; fi
  if (( s + SETTLE <= NOW && s > best )); then best=$s; pick=$f; fi
done
(( best )) || pick=$pick0

if [[ "${1:-}" == --status ]]; then
  say "The Pi's date: $(day "$NOW")"
  for f in "${series[@]}"; do
    mark="  "; if [[ -f "$D/alexandria.crt" && "$(fp "$f")" == "$(fp "$D/alexandria.crt")" ]]; then mark="=>"; fi
    say "$mark $(basename "$f" .crt)  $(day "$(field "$f" startdate)") to $(day "$(field "$f" enddate)")"
  done
  exit 0
fi

if (( NOW < first || NOW > last )); then
  die "the Pi's date is $(day "$NOW"), outside the certificates ($(day "$first") to $(day "$last")); nothing changed. Check the clock."
fi
if [[ -f "$D/alexandria.crt" && "$(fp "$pick")" == "$(fp "$D/alexandria.crt")" ]]; then
  say "$(basename "$pick" .crt) is already in use, valid to $(day "$(field "$pick" enddate)")"
  exit 0
fi

# Never put in a certificate that nginx or the tablets would refuse.
openssl verify -attime "$NOW" -CAfile "$D/alexandria-root.crt" "$pick" >/dev/null || die "$pick does not verify against the root"
[[ "$(openssl x509 -in "$pick" -noout -pubkey)" == "$(openssl pkey -in "$D/alexandria.key" -pubout)" ]] || die "$pick is not for this key"

if [[ -f "$D/alexandria.crt" ]]; then cp -p "$D/alexandria.crt" "$D/alexandria.crt.before"; fi
install -m 644 "$pick" "$D/alexandria.crt.new"
mv -f "$D/alexandria.crt.new" "$D/alexandria.crt"       # one rename: nginx never sees half a change
say "Now using $(basename "$pick" .crt), valid to $(day "$(field "$pick" enddate)")"
[[ "${1:-}" == --no-reload ]] && exit 0

# nginx also serves Mail's port 8443 from the same file. If nginx isn't running it reads the file when it starts.
if systemctl is-active --quiet nginx; then
  if nginx -t 2>/dev/null && systemctl reload nginx; then say "nginx reloaded"
  else
    if [[ -f "$D/alexandria.crt.before" ]]; then mv -f "$D/alexandria.crt.before" "$D/alexandria.crt"; fi
    die "nginx would not reload, so the previous certificate was put back (see: sudo nginx -t)"
  fi
fi
