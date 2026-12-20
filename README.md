# era5-clear-sky

**When is the best time of year to image a region from space?** This tool turns 30+ years
of free [ERA5](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels)
reanalysis cloud cover into clear-sky probabilities per month and per region.

Useful for planning optical satellite acquisitions, drone or aerial surveys, field
campaigns and solar projects: *"What are the odds of a cloud-free look at the Akmola region
in October at the time of the Sentinel-2 overpass?"*

<!-- TODO: add a map of July clear-sky probability over Kazakhstan and a month x region table -->

## What you get
- `clear_probability.nc`: gridded probability (0.25°) for each month, opens in QGIS
- `clear_prob_by_month.csv`: region x month table, area-weighted
- `clear_prob_long.csv`: the same in long form, plus the expected number of revisits for one
  clear look (1/p; real cloud is persistent, so treat it as a lower bound)

## Install
```bash
pip install "era5-clear-sky[download] @ git+https://github.com/DmitriyChumachenko-work/era5-clear-sky"
```

## 1. Get the data (free)
1. Create a free account at the [Copernicus Climate Data Store](https://cds.climate.copernicus.eu/).
2. Accept the ERA5 single levels licence on the dataset page.
3. Put your API key in `~/.cdsapirc` as described in the
   [CDS API how-to](https://cds.climate.copernicus.eu/how-to-api). Never commit this file.

```bash
# Kazakhstan, 2015-2024, 06 UTC (about 11:00 local, near the Sentinel-2 overpass)
era5-clearsky download -o era5_kz.nc --years 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 \
    --area 56 46 40 88 --hours 6
```

## 2. Compute the statistics
```bash
era5-clearsky stats era5_kz.nc --regions regions.geojson --name-field name --threshold 0.2 -o results/
```
`regions.geojson` is any polygon layer in WGS 84, for example administrative boundaries
from [geoBoundaries](https://www.geoboundaries.org/) or your own fields.

## Method
- A sample counts as clear when ERA5 total cloud cover is below the threshold (default 0.2).
- The probability is the share of clear samples per month, per 0.25° cell.
- Region values are weighted by cos(latitude) and by the share of each cell inside the region,
  so cells on the boundary count by their part and small regions are not over- or under-counted.
- Files that mix final ERA5 and preliminary ERA5T (`expver`) are merged, and 0–360° longitudes are
  converted.
- ERA5 is a model reanalysis at about 31 km: it shows climatology, not individual clouds.

## Tests
Tests use a small synthetic ERA5-like file, no download needed:
```bash
pip install -e .[test]
pytest
```

## License
MIT. ERA5 data: Copernicus Climate Change Service, see the CDS licence.
