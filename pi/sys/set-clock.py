#!/usr/bin/env python3
"""alx-set-clock: set the Pi's date and time, and its battery-backed clock, without the internet. Runs as root.

Installed as /usr/local/sbin/alx-set-clock by sys-setup.sh. The System page's button runs it through sudo, and takes
only a number of seconds (Unix time) on standard input. By hand, from the PC, in WSL:
    pissh "echo $(date +%s) | sudo alx-set-clock"
"""
import calendar, fcntl, os, struct, subprocess, sys, time

OLDEST = calendar.timegm((2026, 12, 1, 0, 0, 0))      # the same limits as sysd.py
NEWEST = calendar.timegm((2047, 1, 1, 0, 0, 0))
SAVED = "/var/lib/systemd/timesync/clock"             # systemd never starts the clock earlier than this file's date
RTC_SET_TIME = 0x4024700A


def main():
    try:
        t = int(sys.stdin.readline(32).strip())
    except ValueError:
        sys.exit("alx-set-clock: give a number of seconds on standard input")
    if not OLDEST <= t <= NEWEST:
        sys.exit("alx-set-clock: that date is out of range")
    began = time.monotonic()
    # timesyncd would pull an earlier date back up to the saved one, so it is stopped while both change.
    sync = subprocess.run(["systemctl", "is-active", "--quiet", "systemd-timesyncd"]).returncode == 0
    if sync:
        subprocess.run(["systemctl", "stop", "systemd-timesyncd"], check=True)
    try:
        t += time.monotonic() - began
        time.clock_settime(time.CLOCK_REALTIME, t)
        if os.path.exists(SAVED):
            os.utime(SAVED, (t, t))
        try:
            g = time.gmtime()
            with open("/dev/rtc0", "rb") as f:
                fcntl.ioctl(f, RTC_SET_TIME, struct.pack("9i", g.tm_sec, g.tm_min, g.tm_hour, g.tm_mday, g.tm_mon - 1,
                                                         g.tm_year - 1900, 0, 0, 0))
        except OSError as e:
            print("alx-set-clock: the battery clock was not set (%s)" % e, file=sys.stderr)
    finally:
        if sync:
            subprocess.run(["systemctl", "start", "systemd-timesyncd"])
    print(time.strftime("The Pi's clock now says %a %b %d %Y, %H:%M %Z"))


if __name__ == "__main__":
    main()
