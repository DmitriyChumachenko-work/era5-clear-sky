"""era5-clearsky: download ERA5 cloud cover and build clear-sky tables per region."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from shapely.geometry import shape

from .stats import clear_probability_grid, load_tcc, region_table


def _regions(path: Path, name_field: str) -> dict:
    gj = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for i, f in enumerate(gj["features"] if gj.get("type") == "FeatureCollection" else [gj]):
        base = name = str((f.get("properties") or {}).get(name_field) or f"region_{i}")
        n = 2
        while name in out:  # two regions may share a name; keep both
            name, n = f"{base} ({n})", n + 1
        out[name] = shape(f.get("geometry", f))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Clear-sky probability from ERA5 total cloud cover.")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download", help="download ERA5 total cloud cover (needs ~/.cdsapirc)")
    d.add_argument("-o", "--out", type=Path, required=True)
    d.add_argument("--years", type=int, nargs="+", required=True)
    d.add_argument("--area", type=float, nargs=4, metavar=("N", "W", "S", "E"), required=True)
    d.add_argument("--hours", type=int, nargs="+", default=[6],
                   help="UTC hours, e.g. the local overpass time of your satellite")

    s = sub.add_parser("stats", help="clear-sky probability per month and region")
    s.add_argument("era5", type=Path, help="ERA5 NetCDF from the download step")
    s.add_argument("--regions", type=Path, required=True, help="GeoJSON with region polygons")
    s.add_argument("--name-field", default="name")
    s.add_argument("--threshold", type=float, default=0.2, help="cloud fraction counted as clear")
    s.add_argument("-o", "--out-dir", type=Path, default=Path("clear_sky"))

    a = p.parse_args(argv)
    if a.cmd == "download":
        from .download import download_tcc
        print(f"[ok] {download_tcc(a.out, a.years, tuple(a.area), a.hours)}")
        return 0

    prob = clear_probability_grid(load_tcc(a.era5), a.threshold)
    table, long = region_table(prob, _regions(a.regions, a.name_field))
    a.out_dir.mkdir(parents=True, exist_ok=True)
    prob.to_netcdf(a.out_dir / "clear_probability.nc")
    table.to_csv(a.out_dir / "clear_prob_by_month.csv")
    long.to_csv(a.out_dir / "clear_prob_long.csv", index=False)
    print(table.round(2).to_string())
    print(f"[ok] results in {a.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
