import sys, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET, collections
BASE = "https://rex.libraries.wsu.edu/view/oai/01ALLIANCE_WSU/request"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"}
NS = {"o": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
out = open(sys.argv[1], "w", encoding="utf-8")
q = {"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": "WSU_EXT_PUBS"}
n = 0; decades = collections.Counter()
while True:
    x = ET.fromstring(urllib.request.urlopen(urllib.request.Request(BASE + "?" + urllib.parse.urlencode(q), headers=UA), timeout=120).read())
    for r in x.iterfind(".//o:record", NS):
        if r.find("o:header", NS).get("status") == "deleted": continue
        md = r.find(".//o:metadata", NS)
        if md is None: continue
        g = lambda t: [e.text or "" for e in md.iter("{%s}%s" % (NS["dc"], t))]
        dl = [i for i in g("identifier") if "/view/delivery/" in i]
        date = (g("date") or [""])[0]; title = " ".join((g("title") or [""])[0].split())
        out.write("\t".join([date, title, " ".join(dl)]) + "\n"); n += 1
        decades[date[:3] + "0s" if date[:4].isdigit() else "undated"] += 1
    tok = x.find(".//o:resumptionToken", NS)
    if tok is None or not (tok.text or "").strip(): break
    q = {"verb": "ListRecords", "resumptionToken": tok.text.strip()}
    print(f"\r{n} records...", end="", file=sys.stderr); time.sleep(1)
print(f"\n{n} records", file=sys.stderr)
for k in sorted(decades): print(f"  {k}: {decades[k]}", file=sys.stderr)
