"""Build data/nyc_zip_centroids.json: one point per New York City ZIP code.

    python -m scripts.build_zip_centroids path/to/2020_Gaz_zcta_national.txt

Source: U.S. Census Bureau 2020 Gazetteer, ZIP Code Tabulation Areas
https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2020_Gazetteer/2020_Gaz_zcta_national.zip
(public domain). Neighbor uses these points to sort food sites by distance
from a ZIP code without sending the ZIP code anywhere.
"""
import csv
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "nyc_zip_centroids.json"


def borough(zip_code: str):
    z = int(zip_code)
    if 10001 <= z <= 10282:
        return "Manhattan"
    if 10301 <= z <= 10314:
        return "Staten Island"
    if 10451 <= z <= 10475:
        return "Bronx"
    if 11201 <= z <= 11256:
        return "Brooklyn"
    if z in (11004, 11005) or 11101 <= z <= 11109 or 11351 <= z <= 11499 or 11690 <= z <= 11697:
        return "Queens"
    return None


def main(path):
    rows = {}
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            row = {k.strip(): v.strip() for k, v in row.items()}
            place = borough(row["GEOID"])
            if place:
                rows[row["GEOID"]] = [round(float(row["INTPTLAT"]), 5), round(float(row["INTPTLONG"]), 5), place]
    OUT.write_text(json.dumps(dict(sorted(rows.items())), separators=(",", ":")) + "\n")
    print(f"Wrote {len(rows)} ZIP codes to {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
