#!/usr/bin/env python3
"""Snapshot the data that exists only on the Pi into one tar file (audit 13 Nov 2026, R3). Runs ON THE PI with sudo;
workbench/pi-data-backup.sh copies it there, runs it and fetches the result.

    sudo python3 ~/data-snapshot.py [OUT.tar]      default OUT: ~/alx-data-backup/pi-data-latest.tar

What goes in (everything else on the Pi can be rebuilt from the repo and the staging drive):
    post/      Mail and Calendar: post.sqlite and the photos in files/
    weather/   weather.sqlite (every reading) and the station names
    sys/       sys.sqlite (30 days of readings, events, the control PIN as a hash)
    games/     games in progress and scores
Databases are copied with SQLite's own backup, so a snapshot taken while the services run is still consistent.
Not included: the WiFi profile, TLS keys and /etc/alexandria/sys-secret (secrets, made again by their setup scripts).
The file is written for the login user only (mode 600): it holds the household's messages, unencrypted.
Python standard library only.
"""
import io, os, pwd, sqlite3, sys, tarfile, tempfile, time

SOURCES = [   # (name in the tar, folder on the Pi)
    ("post", "/srv/library/_system/post"),
    ("weather", "/srv/library/_system/weather"),
    ("sys", "/srv/library/_system/sys"),
    ("games", "/var/lib/alexandria-games"),
]
EXTRA_FILES = [("weather/weather-stations.json", "/etc/alexandria/weather-stations.json")]
SKIP_END = ("-wal", "-shm", "-journal", ".tmp", ".part")


def snapshot_db(path, tmpdir):
    """A consistent copy of a live SQLite file. Returns (copy path, result of the integrity check)."""
    out = os.path.join(tmpdir, "db-%d.sqlite" % time.time_ns())
    src = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=30)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
        ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        dst.close()
        src.close()
    return out, ok


def main():
    user = os.environ.get("SUDO_USER") or pwd.getpwuid(os.getuid()).pw_name
    pw = pwd.getpwnam(user)
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(pw.pw_dir, "alx-data-backup", "pi-data-latest.tar")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    os.chown(os.path.dirname(out), pw.pw_uid, pw.pw_gid)
    os.chmod(os.path.dirname(out), 0o700)
    part = out + ".part"
    lines, bad = [], 0
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(part, "w") as tar:
        os.chmod(part, 0o600)
        for name, folder in SOURCES:
            if not os.path.isdir(folder):
                lines.append("%-8s not on this Pi (%s)" % (name, folder))
                continue
            n = size = 0
            for root, dirs, files in os.walk(folder):
                dirs.sort()
                for f in sorted(files):
                    full = os.path.join(root, f)
                    rel = name + "/" + os.path.relpath(full, folder)
                    if f.endswith(SKIP_END):
                        continue
                    try:
                        if f.endswith((".sqlite", ".sqlite3", ".db")):
                            copy, ok = snapshot_db(full, tmp)
                            if ok != "ok":
                                bad += 1
                                lines.append("  WRONG: %s failed SQLite's integrity check: %s" % (rel, ok))
                            tar.add(copy, arcname=rel)
                            size += os.path.getsize(copy)
                            os.remove(copy)
                        else:
                            tar.add(full, arcname=rel)
                            size += os.path.getsize(full)
                        n += 1
                    except (OSError, sqlite3.Error) as e:
                        bad += 1
                        lines.append("  WRONG: %s could not be copied: %s" % (rel, e))
            lines.append("%-8s %5d files  %8.1f MB" % (name, n, size / 1e6))
        for rel, full in EXTRA_FILES:
            if os.path.isfile(full):
                tar.add(full, arcname=rel)
        note = ("Alexandria Pi data snapshot\nmade %s on %s\n\n%s\n"
                % (time.strftime("%Y-%m-%d %H:%M %Z"), os.uname().nodename, "\n".join(lines))).encode()
        info = tarfile.TarInfo("SNAPSHOT.txt")
        info.size, info.mtime = len(note), int(time.time())
        tar.addfile(info, io.BytesIO(note))
    os.chown(part, pw.pw_uid, pw.pw_gid)
    os.replace(part, out)
    print("\n".join("  " + x for x in lines))
    print("  %s  %.1f MB" % (out, os.path.getsize(out) / 1e6))
    if bad:
        print("  %d problem(s) above: the snapshot is incomplete" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
