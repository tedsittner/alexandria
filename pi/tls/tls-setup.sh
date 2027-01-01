#!/usr/bin/env bash
# tls-setup.sh — turn on HTTPS for the library (NET-09). Runs on the Pi as the login user (uses sudo).
#
#   bash ~/tls/tls-setup.sh          install the certificate, add the 443 listeners, set up /ca/
#   bash ~/tls/tls-setup.sh --yes    same, without asking before the nginx change
#   bash ~/tls/tls-setup.sh --undo   put the nginx config back as it was before HTTPS
#
# Plain http stays exactly as it is: no redirect to https, no HSTS.
# The bundle holds certificates for the years ahead; alx-cert.timer moves nginx to the next one by itself
# (cert-switch.sh has the how and why).
# Safe to re-run (a renewed certificate is installed the same way; nginx is only edited once).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# The file nginx actually loads: follow the sites-enabled link if it is one (1 Nov: it was a plain
# file, probably after a "sed -i" broke the link, and editing sites-available changed nothing).
SITE="${NGINX_SITE:-$(readlink -f /etc/nginx/sites-enabled/alexandria)}"
SNIPPET=/etc/nginx/snippets/alexandria-tls.conf
TLSDIR=/etc/alexandria/tls
CADIR=/srv/library/_system/ca
BACKUP="$HOME/alexandria-nginx-before-https.conf"
YES=0

say(){ printf '%s\n' "$*"; }
curl(){ command curl --noproxy '*' "$@"; }   # the Pi is always reached directly
die(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }

reload_and_wait(){  # reload is asynchronous: poll until https answers (or, for undo, stops)
  sudo systemctl reload nginx
  local want="$1" i code
  for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -m 3 -w '%{http_code}' --cacert "$TLSDIR/alexandria-root.crt" \
           --resolve alexandria.lan:443:127.0.0.1 https://alexandria.lan/ 2>/dev/null || true)
    if [[ "$want" == up && "$code" == 200 ]]; then return 0; fi
    if [[ "$want" == down && "$code" != 200 ]]; then return 0; fi
    sleep 1
  done
  return 1
}

undo(){
  [[ -f "$BACKUP" ]] || die "no backup at $BACKUP"
  say "== Restoring $SITE from $BACKUP"
  sudo cp "$BACKUP" "$SITE"
  sudo rm -f "$SNIPPET"
  sudo systemctl disable --now alx-cert.timer 2>/dev/null || true
  sudo nginx -t || die "nginx -t failed after restoring; nothing reloaded"
  reload_and_wait down || say "WARNING: https still answers after 20 s; check 'sudo systemctl status nginx'"
  say "Done. nginx is back to http only. The certificate files in $TLSDIR were left in place."
}

case "${1:-}" in
  --undo) undo; exit 0 ;;
  --yes)  YES=1 ;;
  "")     ;;
  *) die "unknown option '$1' (use --yes or --undo)" ;;
esac

# ---------- 1. check what arrived ----------
for f in alexandria.crt alexandria.key alexandria-root.crt ca-index.html cert-switch.sh series; do
  [[ -e "$HERE/$f" ]] || die "$HERE/$f is missing; unpack tls-bundle.tar.gz into ~ first"
done
[[ -f "$SITE" ]] || die "$SITE not found (set NGINX_SITE=... if the site file has another name)"
command -v openssl >/dev/null || die "openssl missing"
command -v python3 >/dev/null || die "python3 missing"

say "== Checking the certificate"
openssl verify -CAfile "$HERE/alexandria-root.crt" "$HERE/alexandria.crt" >/dev/null || die "certificate does not chain to the root"
crt_pub=$(openssl x509 -in "$HERE/alexandria.crt" -noout -pubkey)
key_pub=$(openssl pkey -in "$HERE/alexandria.key" -pubout)
[[ "$crt_pub" == "$key_pub" ]] || die "certificate and key do not match"
now=$(date +%s)
(( now > 1767225600 )) || die "the Pi's clock says $(date); fix the time before installing certificates (HW-08)"
say "   ok, valid until $(openssl x509 -in "$HERE/alexandria.crt" -noout -enddate | cut -d= -f2)"

# ---------- 2. install the files ----------
say "== Installing the certificate in $TLSDIR"
sudo install -d -m 755 -o root -g root "$TLSDIR"
sudo install -m 644 -o root -g root "$HERE/alexandria.crt" "$TLSDIR/alexandria.crt"
sudo install -m 600 -o root -g root "$HERE/alexandria.key" "$TLSDIR/alexandria.key"
sudo install -m 644 -o root -g root "$HERE/alexandria-root.crt" "$TLSDIR/alexandria-root.crt"
sudo rm -rf "$TLSDIR/series"
sudo install -d -m 755 -o root -g root "$TLSDIR/series"
sudo install -m 644 -o root -g root "$HERE"/series/*.crt "$TLSDIR/series/"

say "== Installing the switch to the next certificate (alx-cert.timer)"
sudo install -m 755 -o root -g root "$HERE/cert-switch.sh" /usr/local/sbin/alx-cert-switch
sudo tee /etc/systemd/system/alx-cert.service >/dev/null <<'EOF'
[Unit]
Description=Alexandria: use the HTTPS certificate for today's date
After=nginx.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/alx-cert-switch
EOF
sudo tee /etc/systemd/system/alx-cert.timer >/dev/null <<'EOF'
[Unit]
Description=Alexandria: check the HTTPS certificate at power-on, daily and when the clock is set

[Timer]
OnBootSec=1min
OnCalendar=daily
OnClockChange=yes

[Install]
WantedBy=timers.target
EOF
sudo /usr/local/sbin/alx-cert-switch --no-reload
sudo systemctl daemon-reload
sudo systemctl enable --now alx-cert.timer

say "== Installing the /ca/ page in $CADIR"
sudo install -d -m 755 "$CADIR"
sudo install -m 644 "$HERE/ca-index.html" "$CADIR/index.html"
sudo install -m 644 "$HERE/alexandria-root.crt" "$CADIR/alexandria-root.crt"

# ---------- 3. nginx snippet ----------
snippet_new=$(cat <<EOF
# Alexandria HTTPS (NET-09), written by tls-setup.sh. Included in the library server block.
ssl_certificate     $TLSDIR/alexandria.crt;
ssl_certificate_key $TLSDIR/alexandria.key;
ssl_protocols       TLSv1.2 TLSv1.3;
ssl_session_cache   shared:alexandria_tls:2m;
ssl_session_timeout 1d;
ssl_session_tickets off;

# Root certificate download page, on http and https alike. /ca without the slash goes there too.
location = /ca { return 301 /ca/; }
location ^~ /ca/ {
    alias $CADIR/;
    index index.html;
    types { text/html html; application/x-x509-ca-cert crt; }
    add_header Cache-Control "no-cache";
}
EOF
)

# ---------- 4. find the library server block and plan the edit ----------
plan=$(mktemp); trap 'rm -f "$plan"' EXIT
# nginx 1.25.1+ takes 'http2 on;'; older ones take 'http2' on the listen line (Pi OS trixie has 1.26).
nver=$(sudo nginx -v 2>&1 | sed -n 's|.*nginx/\([0-9.]*\).*|\1|p')
if [[ "$(printf '%s\n' 1.25.1 "$nver" | sort -V | head -1)" == 1.25.1 ]]; then H2=new; else H2=old; fi
rc=0
python3 - "$SITE" "$plan" "$H2" <<'PY' || rc=$?
import re, sys
src, out, h2 = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(src).read()

def blocks(t):
    """Top-level 'server { ... }' blocks as (start, end) offsets, skipping comments and quotes."""
    res, i, depth, n = [], 0, 0, len(t)
    start = None
    while i < n:
        c = t[i]
        if c == '#':
            j = t.find('\n', i); i = n if j < 0 else j; continue
        if c in '"\'':
            j = i + 1
            while j < n and t[j] != c:
                j += 2 if t[j] == '\\' else 1
            i = j + 1; continue
        if c == '{':
            if depth == 0:
                m = re.search(r'(\bserver)\s*$', t[:i])
                start = m.start(1) if m else None
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0 and start is not None:
                res.append((start, i + 1)); start = None
        i += 1
    return res

def strip_comments(s):
    return re.sub(r'#[^\n]*', '', s)

bl = blocks(text)
lib = [b for b in bl if re.search(r'^\s*server_name\b[^;]*\balexandria\.lan\b', strip_comments(text[b[0]:b[1]]), re.M)]
if any(re.search(r'^\s*listen\b[^;]*\b443\b', strip_comments(text[a:b]), re.M) for a, b in bl if (a, b) not in lib):
    print("ANOTHER server block already listens on 443; stopping so nothing is broken.", file=sys.stderr); sys.exit(3)
if len(lib) != 1:
    print(f"Expected exactly one server block with 'server_name ... alexandria.lan', found {len(lib)}.", file=sys.stderr); sys.exit(3)
a, b = lib[0]
body = text[a:b]
if 'alexandria-tls.conf' in body:
    open(out, 'w').write(''); sys.exit(0)        # already done
# last top-level 'listen' line inside the block (depth 1)
depth, line_start, last = 0, a, None
pos = a
for line in body.splitlines(keepends=True):
    code = strip_comments(line)
    if depth == 1 and re.match(r'\s*listen\b', code):
        last = (pos, pos + len(line), re.match(r'\s*', line).group(0))
    depth += code.count('{') - code.count('}')
    pos += len(line)
if last is None:
    print("No 'listen' line found in the library server block.", file=sys.stderr); sys.exit(3)
_, end, indent = last
indent = indent.strip('\n') or '    '
if h2 == 'new':
    lis = (f"{indent}listen 443 ssl default_server;\n"
           f"{indent}listen [::]:443 ssl default_server;\n"
           f"{indent}http2 on;\n")
else:
    lis = (f"{indent}listen 443 ssl http2 default_server;\n"
           f"{indent}listen [::]:443 ssl http2 default_server;\n")
add = (f"{indent}# HTTPS (NET-09), added by tls-setup.sh\n" + lis +
       f"{indent}include snippets/alexandria-tls.conf;\n")
if not text[end-1:end] == '\n':
    add = '\n' + add
open(out, 'w').write(text[:end] + add + text[end:])
PY
[[ $rc -eq 0 ]] || die "could not plan the nginx edit (see above); nothing was changed"

if [[ ! -s "$plan" ]]; then
  say "== nginx already has the HTTPS listeners; only refreshing the snippet"
  echo "$snippet_new" | sudo tee "$SNIPPET" >/dev/null
  sudo nginx -t || die "nginx -t failed; check $SNIPPET"
  reload_and_wait up || die "https did not answer within 20 s after the reload"
else
  say "== Planned change to $SITE:"
  diff -u "$SITE" "$plan" || true
  if [[ $YES -ne 1 ]]; then
    read -r -p "Apply this change? [y/N] " ans
    [[ "$ans" == y || "$ans" == Y ]] || die "not applied; nothing in nginx was changed"
  fi
  cp "$SITE" "$BACKUP"     # the live file has no HTTPS lines yet, so this is the true "before"
  say "   backup: $BACKUP"
  echo "$snippet_new" | sudo tee "$SNIPPET" >/dev/null
  sudo cp "$plan" "$SITE"
  if ! sudo nginx -t; then
    say "nginx -t failed: putting the old config back"
    sudo cp "$BACKUP" "$SITE"; sudo rm -f "$SNIPPET"
    sudo nginx -t && say "   restored; nginx was not reloaded, nothing changed for clients"
    die "HTTPS not enabled"
  fi
  reload_and_wait up || die "https did not answer within 20 s after the reload (try: bash ~/tls/tls-setup.sh --undo)"
fi

# ---------- 5. checks on the Pi ----------
say "== Checks on the Pi"
fails=0
probe(){  # label, expected, curl args...
  local label="$1" want="$2" r; shift 2
  r=$(curl -sS -o /dev/null -m 10 -w '%{http_code} HTTP/%{http_version}' "$@" 2>&1) || true
  if [[ "${r%% *}" == "$want" ]]; then say "  ok    $label  ($r)"; else say "  FAIL  $label  ($r)"; fails=$((fails+1)); fi
}
R=(--cacert "$TLSDIR/alexandria-root.crt")
probe "https over IPv4"        200 "${R[@]}" --resolve alexandria.lan:443:127.0.0.1 https://alexandria.lan/
probe "https over IPv6"        200 "${R[@]}" --resolve "alexandria.lan:443:[::1]" https://alexandria.lan/
probe "https alexandria.local" 200 "${R[@]}" --resolve alexandria.local:443:127.0.0.1 https://alexandria.local/
probe "https /ca/ page"        200 "${R[@]}" --resolve alexandria.lan:443:127.0.0.1 https://alexandria.lan/ca/
ver=$(curl -s -o /dev/null -m 10 -w '%{http_version}' --http2 "${R[@]}" --resolve alexandria.lan:443:127.0.0.1 https://alexandria.lan/ 2>/dev/null || true)
if [[ "$ver" == 2 ]]; then say "  ok    HTTP/2 in use"; else say "  NOTE  HTTP/2 not negotiated (got '$ver'); pages still work"; fi

if sudo systemctl start alx-cert.service && systemctl is-active --quiet alx-cert.timer; then
  say "  ok    the switch to the next certificate runs by itself:"
  sudo /usr/local/sbin/alx-cert-switch --status | sed 's/^/        /'
else say "  FAIL  alx-cert.service (see: journalctl -u alx-cert)"; fails=$((fails+1)); fi

# ---------- 6. firewall: is 443 let in? ----------
rules=$(sudo nft list ruleset 2>/dev/null || true)
input_drop=$(awk '/hook input/ && /policy drop/' <<<"$rules")
if [[ -n "$input_drop" ]]; then
  if [[ "$rules" == *"dport 443"* || "$rules" == *"dport { "*"443"* ]]; then
    say "  ok    firewall: input policy is drop and a rule mentions port 443"
  else
    say "  WARN  firewall: an input chain drops by default and no rule mentions 443. Tablets may not reach https."
    fails=$((fails+1))
  fi
else
  say "  ok    firewall: no input chain drops by default (library_guard filters forwarding and SSH only)"
fi

# ---------- 7. tidy ----------
rm -f "$HERE/alexandria.key" "$HOME/tls-bundle.tar.gz"
say "   removed the private key copy from your home folder (the installed one is in $TLSDIR)"

if [[ $fails -eq 0 ]]; then
  say ""
  say "HTTPS is on. Next: from WSL run 'bash tls-ca.sh check \$(piip)', then install the root"
  say "on each tablet and iPhone from http://alexandria.lan/ca/"
else
  say ""
  say "$fails check(s) need a look. To go back: bash ~/tls/tls-setup.sh --undo"
  exit 1
fi
