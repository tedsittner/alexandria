#!/usr/bin/env python3
"""Write /srv/library/site/status/live.json for the System page (tracker APP-17): CPU temperature, uptime, disk free,
load, power warnings. Run every minute by alx-live.timer as the library user. Python standard library only."""
import json, os, subprocess, time

OUT = os.environ.get("ALX_LIVE_OUT", "/srv/library/site/status/live.json")


def temp_c():
    try:
        return int(open("/sys/class/thermal/thermal_zone0/temp").read().strip()) / 1000.0
    except (OSError, ValueError):
        return None


def uptime():
    try:
        s = float(open("/proc/uptime").read().split()[0])
    except (OSError, ValueError):
        return None
    d, h, m = int(s // 86400), int(s % 86400 // 3600), int(s % 3600 // 60)
    if d:
        return "%d day%s %d h" % (d, "" if d == 1 else "s", h)
    return "%d h %d min" % (h, m) if h else "%d min" % m


def throttled():
    try:
        r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip().split("=")[-1] or None
    except (OSError, subprocess.SubprocessError):
        return None


def main():
    st = os.statvfs("/srv/library")
    d = {"time": int(time.time()), "temp_c": temp_c(), "uptime": uptime(), "throttled": throttled(),
         "load": round(os.getloadavg()[0], 2),
         "disk_free_gb": round(st.f_bavail * st.f_frsize / 1e9, 1), "disk_total_gb": round(st.f_blocks * st.f_frsize / 1e9, 1)}
    if not os.path.isdir(os.path.dirname(OUT)):
        return
    tmp = OUT + ".part"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, OUT)


if __name__ == "__main__":
    main()
