"""Site settings for the Alexandria build: everything that belongs to one household rather than to the library.

The real values live in site.local.env, which is never committed. This module looks for it in order:
  1. the file named by $ALX_SITE_FILE
  2. site.local.env in this folder or any folder above it (the repo root, normally)
  3. ~/.config/alexandria/site.local.env
If none is found, the placeholders below are used and a note is printed, so a fresh copy still builds.

The file is plain NAME=value lines (bash can source it as well):
    ALX_HOME_A_NAME="Home A"
    ALX_HOME_A_LAT=47.61
Lines starting with # are comments. Quotes around a value are optional.

Use from Python:   import sitecfg as S;  S.STAGING, S.HOME_A, S.fill(text)
Use from bash:     eval "$(python3 /path/to/sitecfg.py --sh)"     (exports every ALX_ setting)
Fill a static page: python3 sitecfg.py --fill < page.html > filled.html
Make the example:  python3 sitecfg.py --example > ../site.example.env
"""
import os
import re
import shlex
import sys

# Every setting, with a placeholder value and one line on what it is. The order is the order of site.example.env.
DEFAULTS = [
    ("# The two places the library is written for (decimal degrees). The briefings, the drift tool and the", None, None),
    ("# map use them; text in the catalog says {{SITE_A}} and {{SITE_B}} where these names go.", None, None),
    ("ALX_HOME_A_NAME", "Home A", "short name of the first place"),
    ("ALX_HOME_A_LAT", "47.6062", "its latitude"),
    ("ALX_HOME_A_LON", "-122.3321", "its longitude"),
    ("ALX_HOME_B_NAME", "Home B", "short name of the second place"),
    ("ALX_HOME_B_LAT", "47.6588", "its latitude"),
    ("ALX_HOME_B_LON", "-117.4260", "its longitude"),
    ("ALX_HOME_A_ELEV_M", "50", "ground elevation of the first place, meters (night-sky page)"),
    ("ALX_HOME_B_ELEV_M", "570", "ground elevation of the second place, meters"),
    ("# Exact points for the map's two markers (the briefings above may use a nearby town instead).", None, None),
    ("ALX_MAP_A_LAT", "47.6062", "marker for the first place: latitude"),
    ("ALX_MAP_A_LON", "-122.3321", "and longitude"),
    ("ALX_MAP_B_LAT", "47.6588", "marker for the second place: latitude"),
    ("ALX_MAP_B_LON", "-117.4260", "and longitude"),
    ("", None, None),
    ("# The library's own network, as the tablets see it.", None, None),
    ("ALX_HOSTNAME", "alexandria.lan", "the name tablets type"),
    ("ALX_MDNS_NAME", "alexandria.local", "the Pi's mDNS name on the house network"),
    ("ALX_AP_ADDR", "10.42.0.1", "the Pi's address on its own WiFi"),
    ("", None, None),
    ("# The Pi.", None, None),
    ("ALX_PI_USER", "pi", "the login used for ssh and rsync"),
    ("ALX_PI_HOSTKEY_ALIAS", "alexandria", "ssh HostKeyAlias, so the Pi's changing house-LAN address doesn't matter"),
    ("ALX_PI_LIBRARY", "/srv/library", "the library partition on the Pi"),
    ("ALX_JETSON_USER", "pi", "the login on the Jetson (Ask Alex's optional GPU helper)"),
    ("", None, None),
    ("# The workbench: the WSL machine that builds the library.", None, None),
    ("ALX_WORKBENCH", "/mnt/workbench", "where the staging drive is mounted"),
    ("ALX_STAGING", "/mnt/workbench/staging", "the staging tree (the library as it will be on the Pi)"),
    ("ALX_DELIVERY", "/mnt/c/Alexandria", "the Windows folder new scripts arrive in"),
    ("ALX_WIN_HOME", "/mnt/c/Users/you", "your Windows user folder, as WSL sees it (its Downloads is searched for manual downloads)"),
]
KEYS = [k for k, v, _ in DEFAULTS if v is not None]

# Text tokens that fill() replaces: {{NAME}} is the value of ALX_NAME (e.g. {{MAP_A_LAT}}), plus these short names.
TOKENS = {"SITE_A": "ALX_HOME_A_NAME", "SITE_B": "ALX_HOME_B_NAME"}
_TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")

HERE = os.path.dirname(os.path.abspath(__file__))


def find_file():
    f = os.environ.get("ALX_SITE_FILE")
    if f:
        if not os.path.isfile(f):
            sys.exit("sitecfg: ALX_SITE_FILE=%s does not exist" % f)
        return f
    d = HERE
    while True:
        f = os.path.join(d, "site.local.env")
        if os.path.isfile(f):
            return f
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    f = os.path.expanduser("~/.config/alexandria/site.local.env")
    return f if os.path.isfile(f) else None


def parse(path):
    out = {}
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("export "):
                s = s[7:].lstrip()
            name, eq, val = s.partition("=")
            name = name.strip()
            if not eq or not name.isidentifier():
                sys.exit("sitecfg: %s line %d is not NAME=value" % (path, n))
            val = val.strip()
            if val[:1] in ("'", '"'):
                q = val[0]
                end = val.find(q, 1)
                if end < 0:
                    sys.exit("sitecfg: %s line %d has an unclosed quote" % (path, n))
                val = val[1:end]
            else:
                val = val.split(" #", 1)[0].strip()
            out[name] = val
    return out


def load():
    vals = {k: v for k, v, _ in DEFAULTS if v is not None}
    path = find_file()
    if path:
        got = parse(path)
        unknown = sorted(k for k in got if k.startswith("ALX_") and k not in vals and k != "ALX_SITE_FILE")
        if unknown:
            print("sitecfg: note: %s sets %s, which nothing reads" % (path, ", ".join(unknown)), file=sys.stderr)
        vals.update(got)
    elif __name__ != "__main__" or "--sh" in sys.argv:
        print("sitecfg: note: no site.local.env found, using placeholder places and paths "
              "(see site.example.env)", file=sys.stderr)
    for k in os.environ:                       # an exported ALX_ variable beats the file, for one-off runs
        if k in vals:
            vals[k] = os.environ[k]
    return vals, path


VALUES, SOURCE = load()


def _num(k):
    try:
        return float(VALUES[k])
    except ValueError:
        sys.exit("sitecfg: %s=%r is not a number" % (k, VALUES[k]))


HOME_A = (VALUES["ALX_HOME_A_NAME"], _num("ALX_HOME_A_LAT"), _num("ALX_HOME_A_LON"))
HOME_B = (VALUES["ALX_HOME_B_NAME"], _num("ALX_HOME_B_LAT"), _num("ALX_HOME_B_LON"))
HOSTNAME = VALUES["ALX_HOSTNAME"]
MDNS_NAME = VALUES["ALX_MDNS_NAME"]
AP_ADDR = VALUES["ALX_AP_ADDR"]
PI_USER = VALUES["ALX_PI_USER"]
PI_LIBRARY = VALUES["ALX_PI_LIBRARY"]
JETSON_USER = VALUES["ALX_JETSON_USER"]
WORKBENCH = VALUES["ALX_WORKBENCH"]
STAGING = VALUES["ALX_STAGING"]
DELIVERY = VALUES["ALX_DELIVERY"]
WIN_HOME = VALUES["ALX_WIN_HOME"]


def slug(name):
    """'Lake Cabin' -> 'lake-cabin' (used in file names)."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def fill(text):
    """Replace {{SITE_A}}, {{SITE_B}} and {{X}} (the value of ALX_X, e.g. {{HOSTNAME}}) with this site's values.
    Anything else between double braces is left alone."""
    if "{{" not in text:
        return text

    def one(m):
        key = TOKENS.get(m.group(1), "ALX_" + m.group(1))
        return VALUES[key] if key in VALUES else m.group(0)
    return _TOKEN_RE.sub(one, text)


def example():
    lines = ["# Alexandria site settings: the values that belong to one household, not to the library.",
             "# Copy this file to site.local.env (beside it, or ~/.config/alexandria/site.local.env) and fill it in.",
             "# site.local.env is never committed. Bash scripts source it; Python reads it with catalog/sitecfg.py.",
             "# Regenerate this file with: python3 catalog/sitecfg.py --example > site.example.env", ""]
    for k, v, note in DEFAULTS:
        if v is None:
            lines.append(k)
        else:
            lines.append(('%s="%s"' % (k, v)).ljust(48) + "# " + note)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--example" in sys.argv:
        sys.stdout.write(example())
    elif "--fill" in sys.argv:          # a page or file on stdin, filled in on stdout
        sys.stdout.write(fill(sys.stdin.read()))
    elif "--sh" in sys.argv:
        for k in KEYS:
            print("export %s=%s" % (k, shlex.quote(VALUES[k])))
    else:
        print("settings from: %s" % (SOURCE or "placeholders (no site.local.env found)"))
        for k in KEYS:
            print("  %-22s %s" % (k, VALUES[k]))
