#!/usr/bin/env python3
"""Download Washington State's radio data from the RadioReference.com database web service, for the library's
Radio page: every county's conventional frequencies (by agency and category), statewide and county agencies, and
the trunked systems with their sites, site frequencies and talkgroups.

Runs on the workbench in WSL. Needs python3-zeep (sudo apt-get install -y python3-zeep).

Credentials are read from your own file (lines "Username: ...", "Password: ...", "API key: ..."); they are sent only
to RadioReference, over HTTPS, and are never printed, logged or written anywhere else.

Every answer is cached in /mnt/workbench/work/radioreference/cache/, so an interrupted run picks up where it
stopped and nothing is asked for twice. The service is asked about once a second.

    python3 rr_fetch.py --check     log in, show the subscription and how much there is to fetch, fetch nothing
    python3 rr_fetch.py             fetch everything (resumable), then write the combined file
Output: /mnt/workbench/staging/reference/comms/radioreference-wa-<date>.json
"""
import argparse, datetime, json, os, re, sys, time
import xml.etree.ElementTree as ET


def _site_settings():
    """catalog/sitecfg.py from this repo (site.local.env), or None outside the repo."""
    d = os.path.dirname(os.path.abspath(__file__))
    while not os.path.isfile(os.path.join(d, "catalog", "sitecfg.py")):
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)
    sys.path.insert(0, os.path.join(d, "catalog"))
    import sitecfg
    return sitecfg


_S = _site_settings()
_ALX_WORKBENCH = _S.WORKBENCH if _S else os.environ.get("ALX_WORKBENCH", "/mnt/workbench")
_ALX_STAGING = _S.STAGING if _S else os.environ.get("ALX_STAGING", _ALX_WORKBENCH + "/staging")
_ALX_DELIVERY = _S.DELIVERY if _S else os.environ.get("ALX_DELIVERY", os.path.expanduser("~"))
_ALX_WIN_HOME = _S.WIN_HOME if _S else os.environ.get("ALX_WIN_HOME", os.path.expanduser("~"))

WSDL = "http://api.radioreference.com/soap2/?wsdl&v=latest"
CREDS = _ALX_WIN_HOME + "/RadioreferenceAPIkey.txt"
WORK = _ALX_WORKBENCH + "/work/radioreference"
OUTDIR = _ALX_STAGING + "/reference/comms"
STATE_CODE = "WA"

XSI = "{http://www.w3.org/2001/XMLSchema-instance}"
ENC = "{http://schemas.xmlsoap.org/soap/encoding/}"
ENV = "{http://schemas.xmlsoap.org/soap/envelope/}"
# array types and array-valued fields in the service's WSDL (soap-encoded arrays)
ARRAY_TYPES = {"Agencies", "Cats", "Counties", "Countries", "Freqs", "Metros", "Rectangles", "States", "SubCats",
               "TalkgroupCats", "Talkgroups", "TrsBandplan", "TrsFlavor", "TrsList", "TrsSiteFreqs", "TrsSiteLicenses",
               "TrsSites", "TrsSysid", "TrsType", "TrsVoice", "ctidList", "ctids", "fccFrequencies", "fccLocations",
               "fccRadioServiceCodes", "modes", "proxCallsignResults", "searchFreqResults", "sids", "stidList",
               "stids", "tags", "userFeedBroadcasts", "Array"}
ARRAY_FIELDS = {"cats", "subcats", "trsList", "agencyList", "countyList", "stateList", "rectangles", "sids", "tags",
                "sCounty", "sState", "sysid", "bandplan", "siteLicenses", "siteFreqs"}
INTS = {"int", "integer", "long", "short", "byte", "unsignedInt", "unsignedShort", "unsignedLong", "unsignedByte",
        "nonNegativeInteger", "positiveInteger"}
NUMS = {"decimal", "double", "float"}


class Stop(Exception):
    pass


def local(tag):
    return tag.rsplit("}", 1)[-1]


def conv(e):
    """A soap-encoded element -> plain Python (dict / list / int / float / bool / str / None)."""
    if e.get(XSI + "nil") in ("true", "1"):
        return None
    t = e.get(XSI + "type", "").split(":")[-1]
    kids = list(e)
    if e.get(ENC + "arrayType") is not None or t in ARRAY_TYPES or (kids and all(local(k.tag) == "item" for k in kids)):
        return [conv(k) for k in kids]
    if kids:
        d = {}
        for k in kids:
            d[local(k.tag)] = conv(k)
        for f in ARRAY_FIELDS & d.keys():
            if not isinstance(d[f], list):
                d[f] = [d[f]] if d[f] not in (None, "") else []
        return d
    txt = (e.text or "").strip()
    try:
        if t in INTS:
            return int(txt)
        if t in NUMS:
            return float(txt)
    except ValueError:
        return txt
    if t == "boolean":
        return txt.lower() in ("true", "1")
    return txt


def parse_response(content):
    root = ET.fromstring(content)
    body = root.find(ENV + "Body")
    if body is None:
        raise Stop("the service answered with something that is not a SOAP message")
    fault = body.find(ENV + "Fault")
    if fault is not None:
        msg = (fault.findtext("faultstring") or "").strip() or "unknown fault"
        raise Fault(msg)
    resp = list(body)[0]
    ret = list(resp)
    return conv(ret[0]) if ret else None


class Fault(Exception):
    pass


def read_creds(path):
    if not os.path.exists(path):
        raise Stop("credentials file not found: %s" % path)
    got = {}
    for line in open(path, encoding="utf-8-sig", errors="replace").read().splitlines():
        m = re.match(r"\s*([^:=]{1,30}?)\s*[:=]\s*(.*)$", line)
        if not m:
            continue
        label, value = m.group(1).lower(), m.group(2).strip()
        if "user" in label:
            got["username"] = value
        elif "pass" in label:
            got["password"] = value
        elif "key" in label:
            got["appKey"] = value
    missing = [k for k in ("username", "password", "appKey") if not got.get(k)]
    if missing:
        raise Stop("the credentials file has no %s line (expected lines like 'Username: ...', 'Password: ...', "
                   "'API key: ...')" % " / ".join(missing))
    got.update(version="latest", style="rpc")
    return got


class RR:
    def __init__(self, auth, allow_http, delay):
        try:
            import zeep
        except ImportError:
            raise Stop("python3-zeep is not installed: sudo apt-get install -y python3-zeep")
        self.auth, self.delay = auth, delay
        self.cache = os.path.join(WORK, "cache")
        os.makedirs(self.cache, exist_ok=True)
        self.calls = 0
        client = zeep.Client(WSDL)
        binding = "{http://api.radioreference.com/soap2}RRWsdlBinding"
        address = next(iter(next(iter(client.wsdl.services.values())).ports.values())).binding_options["address"]
        self.client = client
        secure = re.sub(r"^http://", "https://", address)
        self.svc = client.create_service(binding, secure)
        try:
            self._raw("getCountryList", ())      # needs no login: proves HTTPS works before the password is sent
            self.scheme = "HTTPS"
        except Exception as ex:
            if not allow_http:
                raise Stop("the service did not answer over HTTPS (%s). Your password would have to go over plain "
                           "HTTP; run again with --http only if you accept that." % type(ex).__name__)
            self.svc = client.create_service(binding, re.sub(r"^https://", "http://", address))
            self.scheme = "HTTP (plain)"

    def _raw(self, method, args):
        with self.client.settings(raw_response=True):
            r = getattr(self.svc, method)(*args)
        if r.status_code not in (200, 500):
            raise IOError("HTTP %d" % r.status_code)
        return parse_response(r.content)

    def call(self, method, *args):
        """Cached, rate-limited call with the login appended. args are the method's own ids."""
        key = os.path.join(self.cache, "%s-%s.json" % (method, "-".join(str(a) for a in args) or "all"))
        if os.path.exists(key):
            with open(key, encoding="utf-8") as f:
                return json.load(f)
        for attempt in range(4):
            try:
                time.sleep(self.delay)
                self.calls += 1
                out = self._raw(method, args + (self.auth,))
                break
            except Fault as ex:
                text = str(ex)
                if re.search(r"limit|too many|busy|try again|temporar", text, re.I) and attempt < 3:
                    time.sleep((30, 90, 300)[attempt])
                    continue
                if re.search(r"login|password|app ?key|subscri|premium|auth", text, re.I):
                    raise Stop("RadioReference refused the login: %s" % text)
                out = {"_fault": text}       # a real 'not found' kind of answer: cache it, carry on
                break
            except Stop:
                raise
            except Exception as ex:
                if attempt == 3:
                    raise Stop("%s(%s) failed 4 times (%s). Re-run later: everything fetched so far is kept."
                               % (method, ", ".join(map(str, args)), type(ex).__name__))
                time.sleep((5, 15, 45)[attempt])
        tmp = key + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f)
        os.replace(tmp, key)
        return out


def ok(x):
    return isinstance(x, (dict, list)) and not (isinstance(x, dict) and "_fault" in x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="log in and count, fetch nothing else")
    ap.add_argument("--creds", default=CREDS)
    ap.add_argument("--http", action="store_true", help="allow plain HTTP if HTTPS does not work")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1)")
    a = ap.parse_args()
    if not os.path.isfile(_ALX_WORKBENCH + "/.alexandria-workbench"):
        raise Stop("the workbench drive is not mounted")
    rr = RR(read_creds(a.creds), a.http, a.delay)
    print("== connected over %s" % rr.scheme)

    try:
        user = rr._raw("getUserData", (rr.auth,))
    except Fault as ex:
        raise Stop("RadioReference refused the login: %s" % ex)
    print("  logged in; Premium subscription runs until %s" % (user or {}).get("subExpireDate", "?"))
    country = rr.call("getCountryInfo", 1)
    st = next((s for s in country.get("stateList", []) if s.get("stateCode") == STATE_CODE), None)
    if not st:
        raise Stop("Washington was not in the country list")
    state = rr.call("getStateInfo", st["stid"])
    counties = state.get("countyList", [])
    print("  %s: %d counties, %d statewide agencies, %d trunked systems listed at state level"
          % (state.get("stateName"), len(counties), len(state.get("agencyList", [])), len(state.get("trsList", []))))
    if a.check:
        print("== check passed. Run without --check to fetch everything (about an hour; it can be stopped and re-run).")
        return

    t0 = time.time()
    agency_ids, sids = {}, {}
    for s in state.get("trsList", []):
        sids[s["sid"]] = s
    for g in state.get("agencyList", []):
        agency_ids[g["aid"]] = "state"

    def fill_cats(cats, label):
        n = 0
        for c in cats or []:
            for sc in c.get("subcats") or []:
                fr = rr.call("getSubcatFreqs", sc["scid"])
                sc["freqs"] = fr if isinstance(fr, list) else []
                n += len(sc["freqs"])
                for x in sc.get("sids") or []:
                    if isinstance(x, dict) and x.get("sid"):
                        sids.setdefault(x["sid"], {"sid": x["sid"]})
        return n

    out_counties = []
    for i, c in enumerate(sorted(counties, key=lambda c: c.get("countyName", "")), 1):
        info = rr.call("getCountyInfo", c["ctid"])
        if not ok(info):
            print("  county %s: %s" % (c.get("countyName"), info.get("_fault")))
            continue
        n = fill_cats(info.get("cats"), info.get("countyName"))
        for s in info.get("trsList") or []:
            sids.setdefault(s["sid"], s)
        for g in info.get("agencyList") or []:
            agency_ids.setdefault(g["aid"], c["ctid"])
        out_counties.append(info)
        print("  [%2d/%d] %-14s %4d frequencies  (%d requests, %.0f min)"
              % (i, len(counties), info.get("countyName", "?"), n, rr.calls, (time.time() - t0) / 60), flush=True)

    out_agencies = []
    for i, aid in enumerate(sorted(agency_ids), 1):
        info = rr.call("getAgencyInfo", aid)
        if not ok(info):
            continue
        n = fill_cats(info.get("cats"), info.get("agencyName"))
        out_agencies.append(info)
        if i % 10 == 0 or i == len(agency_ids):
            print("  agencies %d/%d  (%d requests, %.0f min)" % (i, len(agency_ids), rr.calls, (time.time() - t0) / 60),
                  flush=True)

    lookups = {"type": {}, "flavor": {}, "voice": {}}
    out_sys = []
    for i, sid in enumerate(sorted(sids), 1):
        det = rr.call("getTrsDetails", sid)
        if not ok(det):
            continue
        sites = rr.call("getTrsSites", sid)
        cats = rr.call("getTrsTalkgroupCats", sid)
        tgs = rr.call("getTrsTalkgroups", sid, 0, 0, 0)
        if not isinstance(tgs, list) or (not tgs and isinstance(cats, list) and cats):
            tgs = []                               # 'all at once' not allowed: ask category by category
            for tc in cats if isinstance(cats, list) else []:
                part = rr.call("getTrsTalkgroups", sid, tc["tgCid"], 0, 0)
                tgs += part if isinstance(part, list) else []
        for k, meth, field in (("type", "getTrsType", "sType"), ("flavor", "getTrsFlavor", "sFlavor"),
                               ("voice", "getTrsVoice", "sVoice")):
            v = det.get(field)
            if v is not None and str(v) not in lookups[k]:
                lookups[k][str(v)] = rr.call(meth, v)
        det.update(sid=sid, sites=sites if isinstance(sites, list) else [], tgcats=cats if isinstance(cats, list) else [],
                   talkgroups=tgs)
        out_sys.append(det)
        print("  [%3d/%d] %-40.40s %3d sites %5d talkgroups  (%d requests, %.0f min)"
              % (i, len(sids), det.get("sName", "?"), len(det["sites"]), len(tgs), rr.calls, (time.time() - t0) / 60),
              flush=True)

    modes = {}
    for coll in (out_counties, out_agencies):
        for x in coll:
            for c in x.get("cats") or []:
                for sc in c.get("subcats") or []:
                    for f in sc.get("freqs") or []:
                        m = str(f.get("mode") or "")
                        if m.isdigit() and m not in modes:
                            modes[m] = rr.call("getMode", int(m))
    lookups["mode"] = modes
    tag_ids = set()
    for coll in (out_counties, out_agencies):
        for x in coll:
            for c in x.get("cats") or []:
                for sc in c.get("subcats") or []:
                    for f in sc.get("freqs") or []:
                        tag_ids.update(t.get("tagId") for t in f.get("tags") or [] if isinstance(t, dict))
    for s in out_sys:
        for tg in s["talkgroups"]:
            tag_ids.update(t.get("tagId") for t in tg.get("tags") or [] if isinstance(t, dict))
    lookups["tag"] = {str(t): rr.call("getTag", t) for t in sorted(x for x in tag_ids if x is not None)}

    day = datetime.date.today().isoformat()
    os.makedirs(OUTDIR, exist_ok=True)
    path = os.path.join(OUTDIR, "radioreference-wa-%s.json" % day)
    doc = {"source": "RadioReference.com database web service (Premium), fetched for personal offline use",
           "fetched": day, "state": {k: state.get(k) for k in ("stid", "stateName")},
           "counties": out_counties, "agencies": out_agencies, "systems": out_sys, "lookups": lookups}
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"))
    os.replace(path + ".part", path)
    nf = sum(len(sc.get("freqs") or []) for coll in (out_counties, out_agencies) for x in coll
             for c in x.get("cats") or [] for sc in c.get("subcats") or [])
    print("== done: %s (%.1f MB)" % (path, os.path.getsize(path) / 1e6))
    print("  %d counties, %d agencies, %d frequencies, %d trunked systems, %d talkgroups; %d requests this run"
          % (len(out_counties), len(out_agencies), nf, len(out_sys), sum(len(s["talkgroups"]) for s in out_sys), rr.calls))


if __name__ == "__main__":
    try:
        main()
    except Stop as ex:
        print("STOP: %s" % ex)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nstopped; everything fetched so far is kept in %s/cache - run again to continue" % WORK)
        sys.exit(1)
