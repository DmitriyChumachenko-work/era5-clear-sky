"""Clear-sky probability per grid cell and per region."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import shapely
import xarray as xr


def load_tcc(path: str | Path) -> xr.DataArray:
    """Open an ERA5 file and return total cloud cover (0..1) with dims time/latitude/longitude."""
    ds = xr.open_dataset(path)
    if "valid_time" in ds.dims or "valid_time" in ds.coords:   # new CDS naming
        ds = ds.rename({"valid_time": "time"})
    var = "tcc" if "tcc" in ds else "total_cloud_cover"
    da = ds[var]
    if "expver" in da.dims:  # final ERA5 and preliminary ERA5T in one file: each fills the gaps of the other
        parts = [da.isel(expver=i, drop=True) for i in range(da.sizes["expver"])]
        da = parts[0]
        for part in parts[1:]:
            da = da.combine_first(part)
    if float(da.longitude.max()) > 180:  # 0..360 grid, while the regions use -180..180
        da = da.assign_coords(longitude=(da.longitude + 180) % 360 - 180).sortby("longitude")
    extra = [d for d in da.dims if d not in ("time", "latitude", "longitude")]
    if extra:  # e.g. 'number' with size 1
        da = da.squeeze(extra, drop=True)
    return da


def clear_probability_grid(tcc: xr.DataArray, threshold: float = 0.2) -> xr.DataArray:
    """Share of time steps with cloud cover below ``threshold``, per month and grid cell."""
    if not 0 < threshold <= 1:
        raise ValueError("threshold is a fraction between 0 and 1")
    clear = (tcc < threshold).where(tcc.notnull())
    prob = clear.groupby("time.month").mean("time")
    prob.name = "clear_probability"
    prob.attrs.update(units="1", threshold=threshold,
                      description=f"fraction of samples with total cloud cover < {threshold}")
    return prob


def _step(values: np.ndarray) -> float:
    return float(np.median(np.abs(np.diff(values)))) if len(values) > 1 else 0.25


def _region_weights(prob: xr.DataArray, geom) -> xr.DataArray:
    """Weight of each grid cell: the share of the cell inside the region times cos(latitude).

    Cells on the boundary count by the part that lies inside, so small regions are not
    over- or under-counted by whole 0.25 degree cells.
    """
    lats, lons = prob.latitude.values, prob.longitude.values
    dy, dx = _step(lats), _step(lons)
    lon, lat = np.meshgrid(lons, lats)
    w = np.zeros(lon.shape)
    minx, miny, maxx, maxy = geom.bounds
    near = (lon + dx / 2 > minx) & (lon - dx / 2 < maxx) & (lat + dy / 2 > miny) & (lat - dy / 2 < maxy)
    if near.any():
        cells = shapely.box(lon[near] - dx / 2, lat[near] - dy / 2, lon[near] + dx / 2, lat[near] + dy / 2)
        shapely.prepare(geom)
        w[near] = shapely.area(shapely.intersection(cells, geom)) / (dx * dy)
    if not (w > 0).any():  # region outside the grid or degenerate: use the nearest cell
        c = geom.centroid
        w[int(np.abs(lats - c.y).argmin()), int(np.abs(lons - c.x).argmin())] = 1.0
    w = w * np.cos(np.deg2rad(lat))  # grid cells shrink towards the poles
    return xr.DataArray(w, dims=("latitude", "longitude"),
                        coords={"latitude": prob.latitude, "longitude": prob.longitude})


def region_table(prob: xr.DataArray, regions: dict[str, object]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Area-weighted clear-sky probability per region and month.

    Also gives the expected wait (in revisits) for one clear look, 1/p, which assumes
    independent days: real cloud is persistent, so treat it as a lower bound.
    """
    if not regions:
        raise ValueError("no regions given")
    rows = []
    for name, geom in regions.items():
        w = _region_weights(prob, geom)
        p = prob.weighted(w).mean(("latitude", "longitude"))
        for month, value in zip(p.month.values, p.values):
            rows.append({"region": name, "month": int(month), "clear_prob": round(float(value), 3),
                         "expected_revisits": round(1 / value, 1) if value > 0 else np.inf})
    df = pd.DataFrame(rows)
    return df.pivot(index="region", columns="month", values="clear_prob"), df
