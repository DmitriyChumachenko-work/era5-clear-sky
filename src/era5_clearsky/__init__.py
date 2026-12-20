"""Clear-sky statistics from ERA5 total cloud cover."""
from .stats import clear_probability_grid, region_table, load_tcc

__all__ = ["clear_probability_grid", "region_table", "load_tcc"]
__version__ = "0.1.0"
