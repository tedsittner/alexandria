#!/usr/bin/env python3
"""Find the map area of an FAA chart GeoTIFF: the big rectangle of chart colour inside the white margin that carries
the legend, title and notes. Reads a small PPM preview (gdal_translate -of PNM -expand rgb -outsize 12.5% 12.5%) and
prints: preview-width preview-height x0 y0 x1 y1 (preview pixels, inclusive). Used by aero-layer.sh."""
import sys
def read_ppm(path):
    d = open(path, "rb").read()
    parts, i = [], 0
    while len(parts) < 4:                       # P6 width height maxval, with comments skipped
        while d[i:i+1].isspace(): i += 1
        if d[i:i+1] == b"#":
            while d[i:i+1] not in (b"\n", b""): i += 1
            continue
        j = i
        while not d[j:j+1].isspace(): j += 1
        parts.append(d[i:j]); i = j
    i += 1
    w, h = int(parts[1]), int(parts[2])
    return w, h, d[i:i + w * h * 3]
def frame(path):
    w, h, px = read_ppm(path)
    ink = bytearray(w * h)
    for k in range(w * h):
        r, g, b = px[3*k], px[3*k+1], px[3*k+2]
        ink[k] = 0 if (r > 235 and g > 235 and b > 235) else 1
    def rowfrac(y, x0, x1): return sum(ink[y*w + x0:y*w + x1 + 1]) / (x1 - x0 + 1)
    def colfrac(x, y0, y1): return sum(ink[y*w + x] for y in range(y0, y1 + 1)) / (y1 - y0 + 1)
    def span(vals, thr):
        """Longest run of values above thr, bridging dips shorter than 3% of the run (labels, white symbols)."""
        idx = [i for i, v in enumerate(vals) if v > thr]
        if not idx:
            return None
        runs, start, prev = [], idx[0], idx[0]
        gap = max(2, len(vals) // 33)
        for i in idx[1:]:
            if i - prev > gap:
                runs.append((start, prev)); start = i
            prev = i
        runs.append((start, prev))
        return max(runs, key=lambda r: r[1] - r[0])
    ys = span([rowfrac(y, 0, w - 1) for y in range(h)], 0.5)
    xs = span([colfrac(x, ys[0], ys[1]) for x in range(w)], 0.8)
    ys = span([rowfrac(y, xs[0], xs[1]) for y in range(h)], 0.8)
    xs = span([colfrac(x, ys[0], ys[1]) for x in range(w)], 0.8)
    return w, h, xs[0], ys[0], xs[1], ys[1]
if __name__ == "__main__":
    print(" ".join(map(str, frame(sys.argv[1]))))
