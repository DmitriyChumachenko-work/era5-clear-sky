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


def _cube(lon):
    import pandas as pd
    import xarray as xr
    t, lat = pd.date_range("2020-01-01", periods=10), np.arange(50, 45, -0.25)
    data = np.broadcast_to(np.where(np.asarray(lon) < np.mean(lon), 0.0, 1.0), (10, len(lat), len(lon)))
    return xr.DataArray(data.copy(), dims=("time", "latitude", "longitude"),
                        coords={"time": t, "latitude": lat, "longitude": lon}, name="tcc")


def test_two_expver_values_are_merged(tmp_path):
    import xarray as xr
    full = _cube(np.arange(60, 62, 0.25))
    final, early = full.where(full.time.dt.day <= 6), full.where(full.time.dt.day > 6)
    xr.concat([final, early], dim=xr.DataArray([1, 5], dims="expver", name="expver")).to_dataset(
        name="tcc").to_netcdf(tmp_path / "e.nc")
    got = load_tcc(tmp_path / "e.nc")
    assert got.dims == ("time", "latitude", "longitude")
    np.testing.assert_allclose(got.values, full.values)


def test_longitude_0_to_360(tmp_path):
    from shapely.geometry import box
    _cube(np.arange(350, 360, 0.25)).to_dataset(name="tcc").to_netcdf(tmp_path / "l.nc")
    prob = clear_probability_grid(load_tcc(tmp_path / "l.nc"))
    _, long = region_table(prob, {"west": box(-9, 46, -7, 48), "east": box(-4, 46, -2, 48)})
    assert dict(zip(long.region, long.clear_prob)) == {"west": 1.0, "east": 0.0}


def test_regions_with_the_same_name_and_single_feature(tmp_path):
    import json
    import pytest
    from shapely.geometry import box, mapping
    from era5_clearsky.cli import _regions
    one = {"type": "Feature", "properties": {"name": "North"}, "geometry": mapping(box(60, 46, 61, 47))}
    (tmp_path / "r.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [one, one]}))
    (tmp_path / "s.geojson").write_text(json.dumps(one))
    assert list(_regions(tmp_path / "r.geojson", "name")) == ["North", "North (2)"]
    assert list(_regions(tmp_path / "s.geojson", "name")) == ["North"]
    with pytest.raises(ValueError, match="no regions"):
        region_table(clear_probability_grid(_cube(np.arange(60, 62, 0.25))), {})


def test_boundary_cells_count_by_their_share():
    # left column of cells always clear (1), right column never (0); the region covers
    # all of the left cell and a quarter of the right one, so the answer is 1 / 1.25 = 0.8
    lat = np.array([50.0])
    lon = np.array([70.0, 70.25])
    prob = xr.DataArray(np.array([[[1.0, 0.0]]]), dims=("month", "latitude", "longitude"),
                        coords={"month": [7], "latitude": lat, "longitude": lon})
    region = box(69.875, 49.875, 70.1875, 50.125)
    wide, _ = region_table(prob, {"r": region})
    assert wide.loc["r", 7] == pytest.approx(0.8, abs=1e-3)
