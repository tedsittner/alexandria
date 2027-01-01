# Building one

The order that worked. Each script explains itself at the top; read that before running it. Most are safe to run again.

## 1. The workbench

A Windows 11 PC with WSL (Ubuntu) does the downloading and building. You need Python 3, GDAL, tippecanoe, the `pmtiles` tool, aria2 and rsync. A plain Linux machine should also work, but the scripts that find the Pi call PowerShell, so those lines would need changing.

- Format a large drive as ext4 and put an empty file named `.alexandria-workbench` at its root. The scripts look for it before they write.
- Set your drive's serial number in `workbench/attach-workbench.ps1` and its UUID in `workbench/workbench`. Copy the second one to `/usr/local/bin/workbench`.
- Add the line from `workbench/fstab-workbench.txt` to `/etc/fstab` in WSL, with your UUID.
- After every restart, run the attach script in an administrator PowerShell, then `workbench mount` in WSL.

Windows can't read ext4 and offers to format the drive each time it is plugged in. Never accept.

Then write your settings file: copy `site.example.env` to `~/.config/alexandria/site.local.env`.

## 2. The Pi

- Raspberry Pi OS Lite, 64-bit, on the NVMe drive. Use key-only SSH.
- Three partitions: boot, a 64 GB root, and the rest as `library`, mounted at `/srv/library`. With the library separate, you can rewrite either one without the other.
- Turn off the built-in WiFi and Bluetooth in `config.txt` (`dtoverlay=disable-wifi`, `dtoverlay=disable-bt`) so the USB adapter is the only radio.
- Disable `NetworkManager-wait-online` and the apt timers. Both assume an internet connection.
- If you fit a rechargeable RTC cell, add `dtparam=rtc_bbat_vchg=3000000`. Never do this with an ordinary CR2032: charging one can make it vent or burn.
- Run `pi/setup/fstab-nofail.sh` so the Pi still starts if the library partition can't be mounted.

## 3. The network

The access point is a NetworkManager profile. Replace `ADAPTER-MAC` with your adapter's address:

```bash
sudo raspi-config nonint do_wifi_country US
sudo nmcli connection add type wifi con-name library-ap ifname '*' ssid "Alexandria Library" \
  802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 \
  802-11-wireless.mac-address ADAPTER-MAC 802-11-wireless.powersave 2 \
  ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled connection.autoconnect yes
```

Then install the reference files from `pi/config/`:

- `dnsmasq-shared.d/alexandria.conf` answers every name with the Pi, so any address a phone tries leads to the library.
- `nftables.conf` stops traffic between WiFi and Ethernet and blocks SSH from WiFi. Don't add `flush ruleset`: it wipes NetworkManager's own rules.
- `nginx/sites-available/alexandria` is the finished web server file. It includes snippets and a certificate that the later setup scripts create, so start without the `include` and `443` lines and let each script add its own.

## 4. Content

`acquire/README.md` describes the main download list. `make resolve` in `acquire/` shows every file and its size without downloading. The folders beside it handle single sources, such as drug labels, US law and court opinions. The scripts respect `robots.txt`, and list anything you must download by hand.

Everything lands in the staging folder on the workbench drive, with a checksum in `MANIFEST.sha256`. Copy it to `/srv/library` with rsync over Ethernet, then run `sha256sum -c` on the Pi.

## 5. Services on the Pi

Copy each script to the Pi and run it there. Its header gives the exact command.

| Script | Adds |
|---|---|
| `pi/setup/kiwix-setup.sh` | Kiwix, for the ZIM books |
| `pi/setup/files-setup.sh`, `reader-setup.sh` | file serving, e-book and PDF readers |
| `pi/pdfsearch/pdfsearch-setup.sh` | search inside the PDFs (build the index first with `catalog/pdfindex.py`) |
| `pi/mapsearch/mapsearch-setup.sh` | the map's search box |
| `pi/llm/llm-setup.sh` | Ask Alex |
| `pi/jetson/` | Ask Alex on a Jetson, optional |
| `pi/live/alx-live-setup.sh` | live readings and saved weather forecasts |
| `pi/sys/sys-install.sh` | system monitor and controls |
| `apps/games/games-setup.sh`, `apps/weather/weather-setup.sh`, `apps/post/post-setup.sh` | games, weather, mail |

For forecasts, list your places on the Pi in `/etc/alexandria/forecast-places.json`: `[["Home", 47.61, -122.33]]`.

## 6. HTTPS

Browsers allow GPS and keeping the screen awake only on secure pages. `pi/tls/tls-ca.sh` makes a private certificate authority on the workbench, limited to the library's own names. It makes certificates for the next 20 years in one go, because iPhones refuse one that lasts over 825 days. `tls-setup.sh` installs them on the Pi, which moves to the next one by itself. That goes by the Pi's date: if the clock battery runs flat in storage, the home page says so, and the System page (open it on plain `http`) can set the clock from a tablet. Install the root certificate once on each device from `http://alexandria.lan/ca/`. Keep the authority's key and its passphrase in separate places, and off the Pi.

Plain HTTP stays on, so a visitor's phone still works.

## 7. The interface

```bash
bash catalog/site-push.sh        # build the catalog and copy it to the Pi
bash apps/map/map-install.sh     # the map page
bash apps/sky/install.sh         # the night sky
```

The calculator pages are written by the modules in `apps/calcs/src/`. Run `calc-data.sh` first to fetch climate and solar data for your places.

## Lessons that cost time

- Check that the drive is mounted before every write. An rsync to an unmounted folder doesn't fail; it quietly fills the wrong disk.
- Show what a delete would remove first, and run it as a separate step.
- `systemctl reload nginx` returns before the old workers stop. Poll for the new behavior.
- `sed -i` on a symlink replaces the link with a file. Use `--follow-symlinks` for nginx site files.
- With `set -o pipefail`, `cmd | grep -q` can fail when it found a match.
- Listen on IPv6 as well as IPv4, or iPhones on a home network load half a page.
- Chrome on Android downloads PDFs instead of showing them, so every PDF link goes through PDF.js.
- USB adapters for NVMe drives can overheat and hang under sustained writes. Ethernet was more reliable.
