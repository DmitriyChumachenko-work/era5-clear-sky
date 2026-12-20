"""Download ERA5 hourly total cloud cover from the Copernicus Climate Data Store.

Needs a free CDS account and the API key in ~/.cdsapirc (see README).
The key is never read or stored by this package; cdsapi handles it.
"""
from __future__ import annotations

from pathlib import Path


def download_tcc(out: str | Path, years: list[int], area: tuple[float, float, float, float],
                 hours: list[int] = (6,), months: list[int] = range(1, 13)) -> Path:
    """area = (north, west, south, east) in degrees, like the CDS web form."""
    import cdsapi

    out = Path(out)
    request = {
        "product_type": ["reanalysis"],
        "variable": ["total_cloud_cover"],
        "year": [str(y) for y in years],
        "month": [f"{m:02d}" for m in months],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "time": [f"{h:02d}:00" for h in hours],
        "area": list(area),
        "data_format": "netcdf",
        "download_format": "unarchived",
    }
    cdsapi.Client().retrieve("reanalysis-era5-single-levels", request, str(out))
    return out
