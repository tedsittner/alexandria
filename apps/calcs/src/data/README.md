# Data for the calculators

`calc-data.sh` fetches tide constants, the magnetic model, NOAA climate normals and PVWatts solar output for the two places in `site.local.env`. The tide stations and magnetic model are included here.

The planting calendar reads `frost.json`, keyed by place name. Take the dates from the NOAA normals for your nearest station. Without this file the calendar asks for your dates.

    {"Home A": {"last50": "04-10", "last10": "05-01", "last10h": "May 1", "first50": "10-20", "station": "NOAA station name"}}
