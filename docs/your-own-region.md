# Using it somewhere else

The library was built for Washington State. These are the parts tied to that area.

| What | Where to change it |
|---|---|
| Your two places, the map markers and elevations | `site.local.env` |
| Soils and flood zones | `maps/gis-layers.sh`: it builds from whichever survey areas and counties you download |
| Aerial photos | `maps/naip/naip-state.sh`, one state at a time |
| Nautical charts | the state in `maps/chart-layer.sh` |
| Topographic quads | the areas in `acquire/bin/usgs-topo.py` |
| State law, and your county or city code | `acquire/codes/` and the `rcw` item in `catalog/config.py` |
| Well logs near a property | `acquire/codes/wells-page.py` (Washington's well database) |
| Weather radio stations and place names | `catalog/data/noaa-nwr-wa.json` and `wa-places.json` |
| The two counties the radio finder sorts by (King and Spokane are examples) | `HOME` in `catalog/radio.py` |
| Volcanoes, towns and military sites in the drift tool | the lists at the top of `catalog/extras.py` |
| Tide stations | `apps/calcs/src/calc-data.sh` |
| The county map game | `apps/games/rules/conquestwa.py` and `apps/games/tools/conquestwa_gen.py` |

The catalog shows only items whose files are in staging, so leaving out a source leaves out its entry. Search `catalog/config.py` for "Washington" to find the descriptions to reword.
