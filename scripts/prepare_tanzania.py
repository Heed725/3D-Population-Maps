"""Prepare the Tanzania Kontur cells, shoreline and label positions for Blender."""

import argparse
import json
from pathlib import Path
import sqlite3
import struct
from zipfile import ZipFile

import numpy as np
from pyproj import Transformer


PLACES = {
    "Bukoba", "Mwanza", "Musoma", "Kigoma", "Mpanda", "Arusha", "Tanga",
    "Dodoma", "Morogoro", "Zanzibar City", "Chake Chake", "Dar es Salaam",
    "Mbeya", "Songea", "Lindi", "Mtwara",
}
PROJECTION = "+proj=laea +lat_0=-6 +lon_0=35 +units=km"


def cell_vertices(blob):
    # GeoPackage header, followed by little-endian WKB Polygon.
    flags = blob[3]
    envelope_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 7]
    offset = 8 + envelope_bytes
    order = "<" if blob[offset] else ">"
    if struct.unpack_from(order + "2I", blob, offset + 1) != (3, 1):
        raise ValueError("Expected a single-ring H3 polygon")
    count = struct.unpack_from(order + "I", blob, offset + 9)[0]
    xy = np.frombuffer(blob, order + "f8", (count - 1) * 2, offset + 13).reshape(-1, 2)
    if len(xy) > 6:
        incoming = xy - np.roll(xy, 1, axis=0)
        outgoing = np.roll(incoming, -1, axis=0)
        cross = incoming[:, 0] * outgoing[:, 1] - incoming[:, 1] * outgoing[:, 0]
        turns = np.abs(np.arctan2(cross, (incoming * outgoing).sum(axis=1)))
        xy = xy[np.sort(np.argsort(-turns)[:6])]
    if len(xy) != 6:
        raise ValueError("Expected six H3 corners")
    return xy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--population", type=Path, required=True)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--places", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("work"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    grid = Transformer.from_crs(3857, PROJECTION, always_xy=True)
    geo = Transformer.from_crs(4326, PROJECTION, always_xy=True)
    with sqlite3.connect(args.population.resolve().as_uri() + "?mode=ro", uri=True) as db:
        count = db.execute("SELECT COUNT(*) FROM population").fetchone()[0]
        vertices = np.empty((count, 6, 2))
        population = np.empty(count)
        for i, (blob, pop) in enumerate(db.execute("SELECT geom, population FROM population")):
            vertices[i] = cell_vertices(blob)
            population[i] = pop
    x, y = grid.transform(vertices[:, :, 0], vertices[:, :, 1])
    area = np.abs((x * np.roll(y, -1, axis=1) - y * np.roll(x, -1, axis=1)).sum(axis=1)) / 2
    if not np.all((area > 0) & np.isfinite(area)):
        raise ValueError("Invalid projected H3 cell area")

    rings = []
    geometry = json.loads(args.boundary.read_text(encoding="utf-8"))["features"][0]["geometry"]
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    for polygon in polygons:
        ring = polygon[0]
        rings.append(np.column_stack(geo.transform(*np.asarray(ring)[:, :2].T)))
    outlines = np.empty(len(rings), dtype=object)
    outlines[:] = rings
    all_xy = np.vstack(rings)
    bounds = [min(x.min(), all_xy[:, 0].min()), min(y.min(), all_xy[:, 1].min()),
              max(x.max(), all_xy[:, 0].max()), max(y.max(), all_xy[:, 1].max())]
    np.savez_compressed(args.output / "population.npz", x=x, y=y, population=population,
                        area=area, rings=outlines, bounds=bounds)

    places = {}
    with ZipFile(args.places) as archive, archive.open("TZ.txt") as stream:
        for line in stream:
            fields = line.decode("utf-8").rstrip("\n").split("\t")
            name = "Zanzibar City" if fields[1] == "Zanzibar" else fields[1]
            if fields[6] != "P" or name not in PLACES:
                continue
            pop = int(fields[14] or 0)
            if name not in places or pop > places[name][0]:
                places[name] = (pop, *geo.transform(float(fields[5]), float(fields[4])))
    if PLACES - places.keys():
        raise ValueError(f"Missing places: {', '.join(sorted(PLACES - places.keys()))}")
    labels = {name: coords[1:] for name, coords in places.items()}
    (args.output / "places.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    print(f"Prepared {count:,} cells and {len(labels)} city anchors")


if __name__ == "__main__":
    main()
