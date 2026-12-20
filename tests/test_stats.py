import json

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from shapely.geometry import box

from era5_clearsky import clear_probability_grid, load_tcc, region_table
from era5_clearsky.cli import main


@pytest.fixture
def era5_file(tmp_path):
    """Synthetic ERA5-like file: west half always clear in July, east half always cloudy."""
    time = pd.date_range("2020-07-01 06:00", "2020-08-31 06:00", freq="D")
    lat = np.arange(52.0, 49.75, -0.25)
    lon = np.arange(68.0, 72.25, 0.25)
    tcc = np.ones((time.size, lat.size, lon.size)) * 0.9
    july = time.month == 7
    tcc[np.ix_(july, np.arange(lat.size), np.where(lon < 70)[0])] = 0.05
    ds = xr.Dataset({"tcc": (("valid_time", "latitude", "longitude"), tcc)},
                    coords={"valid_time": time, "latitude": lat, "longitude": lon})
    path = tmp_path / "era5.nc"
    ds.to_netcdf(path)
    return path


def test_load_renames_valid_time(era5_file):
    assert load_tcc(era5_file).dims == ("time", "latitude", "longitude")


def test_probability_grid(era5_file):
    prob = clear_probability_grid(load_tcc(era5_file), 0.2)
    assert float(prob.sel(month=7, longitude=68.5, latitude=51.0)) == 1.0
    assert float(prob.sel(month=7, longitude=71.0, latitude=51.0)) == 0.0
    assert float(prob.sel(month=8).max()) == 0.0


def test_bad_threshold(era5_file):
    with pytest.raises(ValueError):
        clear_probability_grid(load_tcc(era5_file), 20)


def test_region_table(era5_file):
    prob = clear_probability_grid(load_tcc(era5_file))
    table, long = region_table(prob, {"west": box(68, 50, 69.5, 52), "east": box(70.5, 50, 72, 52),
                                      "tiny": box(68.51, 51.01, 68.52, 51.02)})
    assert table.loc["west", 7] == 1.0 and table.loc["east", 7] == 0.0
    assert table.loc["tiny", 7] == 1.0  # smaller than a cell -> nearest cell
    assert long.query("region == 'east' and month == 7")["expected_revisits"].iloc[0] == np.inf


def test_cli_stats(era5_file, tmp_path):
    regions = tmp_path / "r.geojson"
    regions.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"name": "Akmola"},
         "geometry": {"type": "Polygon", "coordinates": [list(box(68, 50, 72, 52).exterior.coords)]}}]}))
    out = tmp_path / "res"
    assert main(["stats", str(era5_file), "--regions", str(regions), "-o", str(out)]) == 0
    assert (out / "clear_prob_by_month.csv").exists() and (out / "clear_probability.nc").exists()
