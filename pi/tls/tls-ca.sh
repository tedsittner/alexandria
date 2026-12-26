#!/usr/bin/env bash
# tls-ca.sh — Alexandria's private certificate authority (NET-09). Runs in WSL on the workbench.
#
#   bash tls-ca.sh            make the root CA (first time only) and a server certificate if
#                             there is none or it has under 90 days left; build the bundle for the Pi
#   bash tls-ca.sh renew      issue a new server certificate now and rebuild the bundle
#   bash tls-ca.sh check IP   test the Pi over Ethernet: https with our root, http still working
#   bash tls-ca.sh status     show the root and server certificate dates
#
# Everything lives in ~/alexandria-ca (mode 700). The root key is encrypted with a passphrase you
# choose the first time; it is needed again only to issue a new server certificate.
# A copy of the root (key still encrypted) goes to /mnt/workbench/work/tls-ca-backup when the
# workbench drive is mounted. Put one more copy in cold storage with the passphrase kept apart.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CA="$HOME/alexandria-ca"
OUT="$CA/out"
ROOT_DAYS=7300          # about 20 years
SERVER_DAYS=820         # iOS refuses server certificates over 825 days
RENEW_UNDER_DAYS=90
NAMES_DNS=(alexandria.lan alexandria.local)
NAMES_IP=(10.42.0.1)    # the Pi on its own WiFi. Never the house-LAN address: it changes (NET-05).

say(){ printf '%s\n' "$*"; }
curl(){ command curl --noproxy '*' "$@"; }   # the Pi is always reached directly
die(){ printf 'ERROR: %s\n' "$*" >&2; exit 1; }
command -v openssl >/dev/null || die "openssl is not installed (sudo apt install openssl)"
# Passphrase: prompted for. (ALX_CA_PASS in the environment is used instead, for testing only.)
PASS_OUT=(); PASS_IN=()
if [[ -n "${ALX_CA_PASS:-}" ]]; then PASS_OUT=(-pass env:ALX_CA_PASS); PASS_IN=(-passin env:ALX_CA_PASS); fi

write_cnf(){
  local san="" n i=0
  for n in "${NAMES_DNS[@]}"; do san+="${san:+,}DNS:$n"; done
  for n in "${NAMES_IP[@]}";  do san+="${san:+,}IP:$n"; done
  local nc=""
  for n in "${NAMES_DNS[@]}"; do nc+="${nc:+,}permitted;DNS:$n"; done
  for n in "${NAMES_IP[@]}";  do nc+="${nc:+,}permitted;IP:$n/255.255.255.255"; done
  cat > "$CA/openssl.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no
[dn]
CN = unused
[v3_ca]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
nameConstraints = critical,$nc
[v3_srv]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = $san
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
EOF
}

days_left(){  # days until a certificate expires (negative if expired)
  local end; end=$(openssl x509 -in "$1" -noout -enddate | cut -d= -f2)
  echo $(( ( $(date -d "$end" +%s) - $(date +%s) ) / 86400 ))
}

make_root(){
  say "== Making the root CA (first time only)"
  say "   Choose a passphrase for the root key and write it down. Keep it apart from the key."
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -aes-256-cbc "${PASS_OUT[@]}" -out "$CA/root.key"
  chmod 600 "$CA/root.key"
  openssl req -x509 -new -key "$CA/root.key" "${PASS_IN[@]}" -sha384 -days "$ROOT_DAYS" \
    -subj "/O=Alexandria Library/CN=Alexandria Library Root CA" \
    -config "$CA/openssl.cnf" -extensions v3_ca -out "$CA/root.crt"
  say "   Root CA made, valid until $(openssl x509 -in "$CA/root.crt" -noout -enddate | cut -d= -f2)"
}

make_server(){
  say "== Issuing the server certificate ($SERVER_DAYS days)"
  local tmp; tmp=$(mktemp -d)
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$tmp/alexandria.key"
  openssl req -new -key "$tmp/alexandria.key" -subj "/O=Alexandria Library/CN=${NAMES_DNS[0]}" -out "$tmp/server.csr"
  say "   Enter the root key passphrase:"
  openssl x509 -req -in "$tmp/server.csr" -CA "$CA/root.crt" -CAkey "$CA/root.key" "${PASS_IN[@]}" \
    -set_serial "0x$(openssl rand -hex 16)" -days "$SERVER_DAYS" -sha256 \
    -extfile "$CA/openssl.cnf" -extensions v3_srv -out "$tmp/alexandria.crt"
  openssl verify -CAfile "$CA/root.crt" "$tmp/alexandria.crt" >/dev/null || die "new certificate does not verify against the root"
  # keep the previous pair for reference
  if [[ -f "$CA/alexandria.crt" ]]; then
    local stamp; stamp=$(date +%Y%m%d-%H%M%S)
    mkdir -p "$CA/old"; mv "$CA/alexandria.crt" "$CA/old/alexandria-$stamp.crt"; mv "$CA/alexandria.key" "$CA/old/alexandria-$stamp.key"
  fi
  install -m 600 "$tmp/alexandria.key" "$CA/alexandria.key"
  install -m 644 "$tmp/alexandria.crt" "$CA/alexandria.crt"
  rm -rf "$tmp"
  say "   Server certificate valid until $(openssl x509 -in "$CA/alexandria.crt" -noout -enddate | cut -d= -f2)"
}

backup_root(){
  local wb=$ALX_WORKBENCH
  if [[ -f "$wb/.alexandria-workbench" ]]; then
    mkdir -p "$wb/work/tls-ca-backup"
    cp -p "$CA/root.key" "$CA/root.crt" "$CA/openssl.cnf" "$wb/work/tls-ca-backup/"
    say "   Root CA copied to $wb/work/tls-ca-backup (key still encrypted)"
  else
    say "   NOTE: workbench drive not mounted; root CA not copied to it. Run 'bash tls-ca.sh' again once it is."
  fi
}

build_bundle(){
  say "== Building the bundle for the Pi"
  for f in tls-setup.sh ca-index.html; do [[ -f "$HERE/$f" ]] || die "$f must sit next to tls-ca.sh"; done
  local b="$OUT/tls"; rm -rf "$OUT"; mkdir -p "$b"
  cp "$HERE/tls-setup.sh" "$b/"
  cp "$CA/alexandria.crt" "$CA/alexandria.key" "$b/"
  cp "$CA/root.crt" "$b/alexandria-root.crt"
  local fp expires
  fp=$(openssl x509 -in "$CA/root.crt" -noout -fingerprint -sha256 | cut -d= -f2)
  expires=$(date -d "$(openssl x509 -in "$CA/alexandria.crt" -noout -enddate | cut -d= -f2)" '+%B %-d, %Y')
  sed -e "s|{{FP}}|$fp|" -e "s|{{EXPIRES}}|$expires|" "$HERE/ca-index.html" > "$b/ca-index.html"
  chmod 600 "$b/alexandria.key"
  tar czf "$OUT/tls-bundle.tar.gz" -C "$OUT" tls
  rm -rf "$b"
  chmod 600 "$OUT/tls-bundle.tar.gz"
  say "   $OUT/tls-bundle.tar.gz"
  say ""
  say "Next, in WSL:"
  say "  scp -o HostKeyAlias=alexandria ~/alexandria-ca/out/tls-bundle.tar.gz $ALX_PI_USER@\$(piip):~/"
  say "  pissh \"tar xzf ~/tls-bundle.tar.gz -C ~ && bash ~/tls/tls-setup.sh\""
  say "  bash tls-ca.sh check \$(piip)"
}

status(){
  [[ -f "$CA/root.crt" ]] || { say "No root CA yet."; return; }
  say "Root CA:     $(openssl x509 -in "$CA/root.crt" -noout -enddate | cut -d= -f2)  ($(days_left "$CA/root.crt") days left)"
  say "             SHA-256 $(openssl x509 -in "$CA/root.crt" -noout -fingerprint -sha256 | cut -d= -f2)"
  if [[ -f "$CA/alexandria.crt" ]]; then
    say "Server cert: $(openssl x509 -in "$CA/alexandria.crt" -noout -enddate | cut -d= -f2)  ($(days_left "$CA/alexandria.crt") days left)"
    say "             $(openssl x509 -in "$CA/alexandria.crt" -noout -ext subjectAltName | tail -1 | sed 's/^ *//')"
  fi
}

check(){
  local ip="${1:-}"
  [[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "usage: bash tls-ca.sh check \$(piip)"
  [[ -f "$CA/root.crt" ]] || die "no root CA in $CA"
  local fails=0 r
  probe(){  # label, expected code, curl args...
    local label="$1" want="$2"; shift 2
    r=$(curl -sS -o /dev/null -m 20 -w '%{http_code} HTTP/%{http_version}' "$@" 2>&1) || true
    if [[ "${r%% *}" == "$want" ]]; then say "  ok    $label  ($r)"; else say "  FAIL  $label  ($r)"; fails=$((fails+1)); fi
  }
  say "== Checking the Pi at $ip"
  local R=(--cacert "$CA/root.crt" --resolve "alexandria.lan:443:$ip" --resolve "alexandria.local:443:$ip")
  probe "https home page"            200 "${R[@]}" https://alexandria.lan/
  probe "https alexandria.local"     200 "${R[@]}" https://alexandria.local/
  probe "https Kiwix"                200 "${R[@]}" -L https://alexandria.lan/kiwix/
  probe "https PDF.js viewer"        200 "${R[@]}" https://alexandria.lan/pdfjs/web/viewer.html
  probe "https root download"        200 "${R[@]}" https://alexandria.lan/ca/alexandria-root.crt
  probe "http home page still works" 200 -H "Host: alexandria.lan" "http://$ip/"
  probe "http /ca/ page"             200 -H "Host: alexandria.lan" "http://$ip/ca/"
  local ctype
  ctype=$(curl -sS -o /dev/null -m 10 -w '%{content_type}' -H "Host: alexandria.lan" "http://$ip/ca/alexandria-root.crt" 2>&1 || true)
  if [[ "$ctype" == application/x-x509-ca-cert* ]]; then say "  ok    root served as $ctype"; else say "  FAIL  root served as '$ctype' (want application/x-x509-ca-cert)"; fails=$((fails+1)); fi
  local served
  served=$(echo | openssl s_client -connect "$ip:443" -servername alexandria.lan 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2 || true)
  say "  Pi's certificate expires: ${served:-unknown}"
  if [[ $fails -eq 0 ]]; then say "All checks passed."; else say "$fails check(s) failed."; return 1; fi
}

mkdir -p "$CA" && chmod 700 "$CA"
case "${1:-}" in
  ""|make)
    write_cnf
    [[ -f "$CA/root.crt" ]] || make_root
    if [[ ! -f "$CA/alexandria.crt" ]] || (( $(days_left "$CA/alexandria.crt") < RENEW_UNDER_DAYS )); then make_server
    else say "== Server certificate still has $(days_left "$CA/alexandria.crt") days; keeping it (use 'renew' to force)"; fi
    backup_root; build_bundle ;;
  renew)  write_cnf; [[ -f "$CA/root.crt" ]] || die "no root CA yet; run 'bash tls-ca.sh' first"; make_server; backup_root; build_bundle ;;
  check)  check "${2:-}" ;;
  status) status ;;
  *) die "unknown command '$1' (use: make, renew, check IP, status)" ;;
esac
