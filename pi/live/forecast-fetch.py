#!/usr/bin/env python3
"""Save the National Weather Service forecast for our two places, so the library has a recent one when the internet is
gone (tracker APP-16). Writes /srv/library/site/status/forecast.json, shown at /tools/forecast/.
The places are listed in /etc/alexandria/forecast-places.json: [["Name", latitude, longitude], ...].

Run hourly by alx-forecast.timer as the library user, whenever the Pi happens to have internet (on Ethernet at the house).
With no internet it changes nothing and the last saved forecast stays. A place whose fetch fails keeps its previous
data. Python standard library only; api.weather.gov needs no key, only a User-Agent.
    python3 forecast-fetch.py            fetch and save
    python3 forecast-fetch.py --show     print what is saved
"""
import json, os, sys, time, urllib.request

OUT = os.environ.get("ALX_FORECAST_OUT", "/srv/library/site/status/forecast.json")
PLACES_FILE = os.environ.get("ALX_FORECAST_PLACES", "/etc/alexandria/forecast-places.json")
PLACES = [("Home A", 47.6062, -122.3321), ("Home B", 47.6588, -117.4260)]      # used until that file exists
if os.path.exists(PLACES_FILE):
    PLACES = [tuple(p) for p in json.load(open(PLACES_FILE))]                 # [["Name", 47.6, -122.3], ...]
UA = "AlexandriaOfflineLibrary/1.0 (household offline library; forecast-fetch.py)"
API = "https://api.weather.gov"


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/geo+json, application/ld+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def place(name, lat, lon):
    pt = get("%s/points/%.4f,%.4f" % (API, lat, lon))["properties"]
    fc = get(pt["forecast"])["properties"]
    periods = []
    for p in fc.get("periods", []):
        pop = (p.get("probabilityOfPrecipitation") or {}).get("value")
        periods.append({k: p.get(k) for k in ("name", "startTime", "endTime", "isDaytime", "temperature", "temperatureUnit",
                                               "windSpeed", "windDirection", "shortForecast", "detailedForecast")})
        periods[-1]["pop"] = pop
    out = {"name": name, "lat": lat, "lon": lon, "office": pt.get("gridId"), "updated": fc.get("updateTime") or fc.get("updated"),
           "periods": periods, "alerts": [], "afd": None}
    try:
        al = get("%s/alerts/active?point=%.4f,%.4f" % (API, lat, lon))
        for f in al.get("features", [])[:12]:
            q = f.get("properties", {})
            out["alerts"].append({k: q.get(k) for k in ("event", "headline", "severity", "urgency", "effective", "expires",
                                                         "description", "instruction")})
    except Exception as e:
        out["alerts_error"] = str(e)[:200]
    try:
        lst = get("%s/products/types/AFD/locations/%s" % (API, pt.get("gridId")))
        first = (lst.get("@graph") or [{}])[0]
        if first.get("id"):
            prod = get("%s/products/%s" % (API, first["id"]))
            out["afd"] = {"issued": prod.get("issuanceTime"), "text": prod.get("productText", "")[:40000]}
    except Exception as e:
        out["afd_error"] = str(e)[:200]
    return out


def main():
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT))
        except ValueError:
            old = {}
    if "--show" in sys.argv:
        if not old:
            print("nothing saved yet")
        for p in old.get("places", []):
            print("%s (%s), saved %s:" % (p["name"], p.get("office"), time.ctime(old.get("fetched", 0))))
            for x in p.get("periods", [])[:4]:
                print("  %-16s %s°  %s" % (x["name"], x["temperature"], x["shortForecast"]))
        return
    prev = {p["name"]: p for p in old.get("places", [])}
    places, got = [], 0
    for name, lat, lon in PLACES:
        try:
            places.append(place(name, lat, lon))
            got += 1
        except Exception as e:
            if name in prev:
                places.append(prev[name])
            print("%s: %s" % (name, str(e)[:160]), file=sys.stderr)
    if not got:
        print("no internet or the Weather Service didn't answer: kept the forecast saved %s" % (
            time.ctime(old["fetched"]) if old.get("fetched") else "(none yet)"), file=sys.stderr)
        return
    if not os.path.isdir(os.path.dirname(OUT)):
        print("STOP: %s does not exist (has the catalog been pushed?)" % os.path.dirname(OUT), file=sys.stderr)
        return
    tmp = OUT + ".part"
    with open(tmp, "w") as f:
        json.dump({"fetched": int(time.time()), "places": places}, f)
    os.replace(tmp, OUT)
    print("saved %d of %d places" % (got, len(PLACES)))


if __name__ == "__main__":
    main()
