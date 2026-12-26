SHELL := /bin/bash
STAGING ?= staging

# acquire.sh reads ALEXANDRIA_STAGING from the environment, so STAGING on
# the make command line has to be exported or it is silently ignored and
# the script falls back to ./staging.
export ALEXANDRIA_STAGING := $(STAGING)

.PHONY: help deps resolve search catalog-list acquire status verify verify-quick catalog enrich review curate hesperian hesperian-list topo topo-preview topo-state topo-state-preview manual clean-partial

help:
	@echo "Alexandria — acquire stage"
	@echo ""
	@echo "  make deps      install aria2 and python3 (Debian/Ubuntu/WSL)"
	@echo "  make resolve   dry run: resolve every source, download nothing"
	@echo "  make search Q=wikipedia [L=eng|all]   find book names and flavours"
	@echo "  make catalog-list        every book Kiwix offers, largest first"
	@echo "  make acquire   download everything missing (resumable)"
	@echo "  make status    what has landed so far, and how much"
	@echo "  make manual    list the sources that need a human"
	@echo "  make hesperian-list      show the Hesperian health guides"
	@echo "  make hesperian           fetch them into staging/medical"
	@echo "  make topo-preview        USGS topo quads: see size before fetching"
	@echo "  make topo [AREA=...]     fetch them into staging/maps"
	@echo "  make topo-state-preview  whole of Washington: size it first"
	@echo "  make topo-state          fetch the whole state via aria2"
	@echo ""
	@echo "  make verify    check downloads against published checksums"
	@echo "  make verify-quick        sizes only, no hashing"
	@echo "  make catalog   build catalog.db from what has landed"
	@echo "  make enrich    fill in real titles from the Kiwix catalog"
	@echo "  make review    export the curation queue to review.csv"
	@echo "  make curate    apply the filled review.csv back to the catalog"
	@echo ""
	@echo ""
	@echo "  make acquire ONLY=wikimed      just one source"

deps:
	sudo apt-get update && sudo apt-get install -y aria2 python3 curl rsync sqlite3

resolve:
	@./bin/acquire.sh --dry-run || true

# Look up real Kiwix book names: make search Q=wikipedia
# Deliberately not TERM -- that is a standard environment variable and would
# silently search for "xterm-256color".
catalog-list:
	@./bin/kiwix-resolve.py --list "$(if $(L),$(L),eng)"

search:
	@if [ -z "$(Q)" ]; then echo 'usage: make search Q=wikipedia [L=eng|all]'; exit 2; fi
	@./bin/kiwix-resolve.py --search "$(Q)" "$(if $(L),$(L),eng)"

acquire:
	@if [ -n "$(ONLY)" ]; then ./bin/acquire.sh --only $(ONLY); else ./bin/acquire.sh; fi

status:
	@if [ ! -f $(STAGING)/manifest.tsv ]; then echo "nothing acquired yet"; exit 0; fi
	@column -t -s $$'\t' $(STAGING)/manifest.tsv
	@echo ""
	@echo -n "on disk: "; du -sh $(STAGING) 2>/dev/null | cut -f1

CATALOG ?= $(STAGING)/../catalog/catalog.db

# Verify downloads against the publisher's own checksums, independently of
# the downloader. Cached, so a re-run only hashes what is new or failed.
verify:
	@./bin/verify.py --staging $(STAGING)

# Sizes only -- seconds rather than minutes, catches truncation.
verify-quick:
	@./bin/verify.py --staging $(STAGING) --quick

# Build catalog.db from whatever acquire has landed. Safe to re-run at any
# point during a download; it catalogues what is there.
catalog:
	@mkdir -p $(dir $(CATALOG))
	@./bin/catalog.py --staging $(STAGING) --sources sources.psv --out $(CATALOG)

# Fill in real titles and descriptions for anything catalogued from its
# filename alone. Needs network; writes sidecars so it is a one-time cost.
enrich:
	@./bin/catalog.py --staging $(STAGING) --out $(CATALOG) --enrich

# Export the curation queue -- ranks and "use this when" blurbs.
review:
	@./bin/catalog.py --out $(CATALOG) --review $(dir $(CATALOG))review.csv

# Apply the filled queue back into the catalog.
curate:
	@./bin/catalog.py --out $(CATALOG) --apply $(dir $(CATALOG))review.csv

hesperian:
	@./bin/hesperian.py --out $(STAGING)/medical/hesperian --merge

hesperian-list:
	@./bin/hesperian.py --list

# USGS 7.5-minute topo quads. Always --dry-run first.
# Whole state. Writes an aria2 input file and fetches in parallel --
# at 40+ GB this is worth it over one-at-a-time.
topo-state:
	@./bin/usgs-topo.py --area washington --state WA \
	    --out $(STAGING)/maps/topo --urls-only $(STAGING)/maps/topo-urls.txt
	@mkdir -p $(STAGING)/maps/topo
	@aria2c -i $(STAGING)/maps/topo-urls.txt -j 4 -x 4 --continue=true \
	    --auto-file-renaming=false --console-log-level=warn --summary-interval=60

topo-state-preview:
	@./bin/usgs-topo.py --area washington --state WA --dry-run

topo-preview:
	@./bin/usgs-topo.py --area $(if $(AREA),$(AREA),king) --dry-run

topo:
	@./bin/usgs-topo.py --area $(if $(AREA),$(AREA),king) \
	    --out $(STAGING)/maps/topo

manual:
	@grep -v '^#' sources.psv | awk -F'|' '$$2 ~ /manual/ {gsub(/^ +| +$$/,"",$$1); gsub(/^ +| +$$/,"",$$3); gsub(/^ +| +$$/,"",$$5); print $$1" -> "$$3"\n    "$$5"\n"}'

# Removes aria2 control files for interrupted downloads so the next run starts
# those files fresh. Completed files are untouched.
clean-partial:
	find $(STAGING) -name '*.aria2' -print -delete
