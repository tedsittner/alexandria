# Alexandria

An offline library for a household. A Raspberry Pi 5 with a 2 TB SSD serves about 1.3 TB of reference books, manuals, maps and medical references over its own WiFi network, to any phone or tablet nearby. No internet is needed. If the connection is down for a day or a year, everything here still works.

This repository holds the code that builds and runs it: the scripts that fetch and prepare the content, the generator for the tablet interface, the apps, and the Pi's setup. It does **not** hold the content. [docs/sources.md](docs/sources.md) lists what the library contains and where each item comes from.

This is a public copy of a working private project, with personal details removed. It was built for one household in Washington State, so the maps, law and hazard material cover that state, and some material for its own area is left out. [docs/your-own-region.md](docs/your-own-region.md) says what to change for somewhere else.

## What it does

- **Reference shelves.** More than 80 Kiwix books (Wikipedia, WikiMed, Stack Exchange, iFixit and others) and about 31,000 PDFs, on shelves such as Medical, Water and power, and Repair and build.
- **Search inside the books.** Full-text search over the PDFs, opening at the page with the words highlighted.
- **Ask Alex.** A local language model that answers questions from the library and numbers its sources. It runs on the Pi, or faster on an optional NVIDIA Jetson Orin Nano.
- **Maps.** Streets, aerial photos, nautical and aeronautical charts, relief, flood zones, soils and hazards, with a search box and live GPS position.
- **Tools.** Calculators for water, power, navigation, radio, first aid and farming; a night sky chart; a radio frequency finder; weather from your own station.
- **Household mail and calendar**, and 32 games for one to four tablets.

## Hardware

| Part | Used here |
|---|---|
| Server | Raspberry Pi 5, 16 GB (8 GB should do without the language model; not tested) |
| Storage | 2 TB NVMe SSD on a HAT |
| WiFi | USB adapter that supports access-point mode (Alfa AWUS036ACM, MT7612U chip) |
| Power | 12 V in, through a fused converter to 5 V / 5 A USB-C PD |
| Clock | Rechargeable RTC cell, so the date is right after months unpowered |
| Optional | NVIDIA Jetson Orin Nano on a private Ethernet cable, for the larger language model |
| Workbench | A Windows 11 PC with WSL (Ubuntu) and a large ext4 drive, to download and prepare everything |

## Layout

```
site.example.env   every household-specific setting, with placeholders
catalog/           the site generator, e-book reader, PDF viewer and radio finder
apps/              map, night sky, calculators, games, weather, mail and calendar
acquire/           fetching content and building ZIM books from public sources
maps/              building the map layers
pi/                setup scripts for the Pi and Jetson, HTTPS, search, Ask Alex, system monitor
pi/config/         reference copies of the access point, firewall and web server configuration
workbench/         helpers for the staging drive
tests/             tests for the services (standard library only)
docs/              how to build one, how to adapt it, and what it holds
```

## Start here

1. Read [docs/building-one.md](docs/building-one.md) for the order of the work.
2. Copy `site.example.env` to `~/.config/alexandria/site.local.env` and fill it in. It is ignored by git. `python3 catalog/sitecfg.py` shows the values in use.
3. Run the tests: `python3 -m unittest discover -s tests`

The scripts were written for one setup and assume its folder layout. Expect to read and adjust them, not to run an installer.

## Before you rely on it

- The medical, dosing, radiation and navigation tools are aids for when nothing better is available. They have not been reviewed by a professional body. Check anything important against the source.
- The library WiFi is open by design, so anyone nearby can join and read. Mail needs a PIN, and the firewall keeps WiFi clients away from the wired network and SSH.
- Many sources limit redistribution. Fetch your own copies and follow each source's terms. RadioReference data in particular must not be shared.

## License

The project's own code is under the [MIT License](LICENSE). Vendored libraries, fonts and data keep their own terms, listed in [NOTICE.md](NOTICE.md).
