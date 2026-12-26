#!/usr/bin/env bash
# Alexandria — acquire stage.
#
# Reads sources.psv, resolves each entry, downloads what is missing or
# incomplete into STAGING, and records what landed. Safe to interrupt and
# safe to re-run: finished files are skipped, partial files resume.
#
#   ./bin/acquire.sh              fetch everything not already present
#   ./bin/acquire.sh --dry-run    resolve and report, download nothing
#   ./bin/acquire.sh --only ID    just one source id
#
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGING="${ALEXANDRIA_STAGING:-$ROOT/staging}"
MANIFEST="$STAGING/manifest.tsv"
LOG="$STAGING/acquire.log"
SOURCES="$ROOT/sources.psv"

DRY=0
ONLY=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY=1; shift ;;
    --only)    ONLY="${2:-}"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

# A `wsl --mount` attachment does not survive a reboot or `wsl --shutdown`,
# and when it drops, the mount point silently reverts to an ordinary folder on
# the virtual disk -- so a download lands on C: and looks entirely normal.
# The sentinel lives on the external drive itself: no sentinel, no drive.
SENTINEL_DIR="$(dirname "$STAGING")"
SENTINEL="$SENTINEL_DIR/.alexandria-workbench"
# A dry run writes nothing, so it has no reason to care where the drive is.
if [[ $DRY -eq 0 && "${ALEXANDRIA_REQUIRE_MOUNT:-1}" != "0" ]]; then
  if [[ -d "$SENTINEL_DIR" && ! -f "$SENTINEL" ]]; then
    echo "ERROR: $SENTINEL_DIR has no .alexandria-workbench marker." >&2
    echo "       The workbench drive is probably not mounted, and this run" >&2
    echo "       would download onto the system disk instead." >&2
    echo >&2
    echo "  Re-attach it (admin PowerShell):  .\\attach-workbench.ps1" >&2
    echo "  Then check:                       df -h $SENTINEL_DIR" >&2
    echo >&2
    echo "  First time setting up this drive? Create the marker once:" >&2
    echo "      touch $SENTINEL" >&2
    echo >&2
    echo "  To override deliberately: ALEXANDRIA_REQUIRE_MOUNT=0 make acquire" >&2
    exit 1
  fi
fi

mkdir -p "$STAGING"
[[ -f "$MANIFEST" ]] || printf 'id\tcategory\tbytes\tfile\tfetched_at\n' > "$MANIFEST"

# The log appends across runs, so mark where each one starts -- otherwise old
# failures read as current ones.
printf '\n===== run %s%s =====\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  "$([[ $DRY -eq 1 ]] && echo ' (dry run)')" >> "$LOG"

log() { printf '%s  %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG"; }

# Trim surrounding whitespace using shell builtins. Not xargs: xargs applies
# quote parsing, so an apostrophe in a field would break the run.
trim() { local s="$1"; s="${s#"${s%%[![:space:]]*}"}"; printf '%s' "${s%"${s##*[![:space:]]}"}"; }

have_aria() { command -v aria2c >/dev/null 2>&1; }

# ---------------------------------------------------------------- downloading
# aria2c is strongly preferred: it reads .meta4 metalinks, so it picks a mirror
# and verifies the published checksum itself, and it resumes cleanly. curl is
# the fallback and gets no checksum verification from a metalink.
download() {
  local url="$1" dest_dir="$2"
  if have_aria; then
    aria2c \
      --dir="$dest_dir" \
      --continue=true \
      --max-connection-per-server=4 \
      --split=4 \
      --min-split-size=16M \
      --auto-file-renaming=false \
      --allow-overwrite=false \
      --check-integrity=true \
      --summary-interval=30 \
      --console-log-level=warn \
      "$url"
  else
    local name; name="$(basename "${url%%\?*}")"
    name="${name%.meta4}"
    curl --fail --location --continue-at - \
         --retry 5 --retry-delay 10 --retry-connrefused \
         --output "$dest_dir/$name" "$url"
  fi
}

record() {
  local id="$1" category="$2" bytes="$3" file="$4"
  printf '%s\t%s\t%s\t%s\t%s\n' \
    "$id" "$category" "$bytes" "$file" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$MANIFEST"
}

already_have() {
  local id="$1"
  grep -q "^${id}	" "$MANIFEST" 2>/dev/null
}

# --------------------------------------------------------------------- main
total=0; fetched=0; skipped=0; failed=0; todo=0

while IFS='|' read -r id kind locator category notes; do
  id="$(trim "${id:-}")"
  [[ -z "$id" || "$id" == \#* ]] && continue
  kind="$(trim "${kind:-}")"
  locator="$(trim "${locator:-}")"
  category="$(trim "${category:-uncategorized}")"
  [[ -z "$category" ]] && category="uncategorized"

  [[ -n "$ONLY" && "$ONLY" != "$id" ]] && continue
  total=$((total + 1))

  dest="$STAGING/$category"
  mkdir -p "$dest"

  case "$kind" in
    manual)
      todo=$((todo + 1))
      log "TODO  $id — fetch by hand: $locator"
      ;;

    kiwix)
      if already_have "$id"; then
        skipped=$((skipped + 1)); log "SKIP  $id — already in manifest"; continue
      fi
      err="$(mktemp)"
      line="$("$ROOT/bin/kiwix-resolve.py" "$locator" 2>"$err")"; rc=$?
      cat "$err" >> "$LOG"
      if [[ $rc -eq 4 ]]; then
        rm -f "$err"
        log "ABORT — Kiwix catalog unreachable. Check your connection, then re-run;"
        log "        everything already downloaded will be skipped."
        exit 1
      fi
      if [[ $rc -ne 0 ]]; then
        # Show the resolver's own reason here rather than sending the reader
        # to a log: the reason is usually the whole fix.
        failed=$((failed + 1))
        log "FAIL  $id ($locator)"
        while IFS= read -r l; do [[ -n "$l" ]] && log "      $l"; done < "$err"
        rm -f "$err"
        continue
      fi
      rm -f "$err"
      IFS=$'\t' read -r rname rbytes rurl rmeta <<< "$line"
      human=$(( rbytes / 1000000 ))
      if [[ $DRY -eq 1 ]]; then
        log "DRY   $id — $rname (${human} MB)"; continue
      fi
      log "GET   $id — $rname (${human} MB)"
      if download "$rurl" "$dest"; then
        # The ZIM's real filename carries a build date the resolver does not
        # know, so find what actually landed rather than assuming the name.
        got="$(find "$dest" -maxdepth 1 -name "${rname}*.zim" -print -quit)"
        [[ -z "$got" ]] && got="$dest/${rname}.zim"
        [[ -n "$rmeta" ]] && printf '%s\n' "$rmeta" > "${got}.meta.json"
        record "$id" "$category" "$rbytes" "$got"
        fetched=$((fetched + 1)); log "OK    $id"
      else
        rm -f "$before"; failed=$((failed + 1)); log "FAIL  $id — download error"
      fi
      ;;

    url)
      if already_have "$id"; then
        skipped=$((skipped + 1)); log "SKIP  $id — already in manifest"; continue
      fi
      name="$(basename "${locator%%\?*}")"
      if [[ $DRY -eq 1 ]]; then
        log "DRY   $id — $locator"; continue
      fi
      log "GET   $id — $name"
      before="$(mktemp)"; ls -1 "$dest" 2>/dev/null | sort > "$before"
      if download "$locator" "$dest"; then
        # A publisher may serve the file under a different name than the URL
        # implies -- Geofabrik redirects 'washington-latest.osm.pbf' to a
        # dated one. Record what actually arrived, not what was asked for.
        got="$dest/$name"
        if [[ ! -f "$got" ]]; then
          after="$(mktemp)"; ls -1 "$dest" 2>/dev/null | sort > "$after"
          new="$(comm -13 "$before" "$after" | grep -v '\.\(meta4\|aria2\)$' | head -1)"
          rm -f "$after"
          [[ -n "$new" ]] && got="$dest/$new"
        fi
        rm -f "$before"
        bytes="$(stat -c%s "$got" 2>/dev/null || echo 0)"
        record "$id" "$category" "$bytes" "$got"
        fetched=$((fetched + 1)); log "OK    $id"
      else
        rm -f "$before"; failed=$((failed + 1)); log "FAIL  $id — download error"
      fi
      ;;

    *)
      failed=$((failed + 1)); log "FAIL  $id — unknown kind '$kind'"
      ;;
  esac
  # Strip CR: editing sources.psv in Notepad or any Windows editor gives the
  # file CRLF endings, and a trailing \r would otherwise land inside a field
  # and silently corrupt every path.
done < <(tr -d '\r' < "$SOURCES")

log "---- $total sources: $fetched fetched, $skipped skipped, $failed failed, $todo manual"
[[ $failed -gt 0 ]] && exit 1
exit 0
