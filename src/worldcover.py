"""Sample ESA WorldCover v200 at the centers of SceneBaker ground cells."""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np

from .projection import LocalProjection


def _tile_url(lat: int, lon: int) -> str:
    tile = f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"
    return ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
            f"ESA_WorldCover_10m_2021_v200_{tile}_Map.tif")


def read_worldcover(
    source: str | Path,
    projection: LocalProjection,
    bounds: tuple[float, float, float, float],
    grid_size: int,
) -> np.ndarray:
    """Read only the needed windows. Row zero is south in the mesh, north in a COG."""
    try:
        import rasterio
        from rasterio.errors import RasterioIOError
    except ImportError as exc:
        raise ImportError("WorldCover requires the optional package rasterio") from exc

    x0, y0, x1, y1 = bounds
    n = max(1, grid_size - 1)
    t = (np.arange(n) + 0.5) / n
    xs, ys = x0 + t * (x1 - x0), y0 + t * (y1 - y0)
    lat, lon = np.array([projection.unproject(x, y) for y in ys for x in xs]).T
    result = np.zeros(n * n, dtype=np.uint8)
    if source == "auto":
        # Rasters include the north and west edges, and exclude the south and east edges.
        south = (np.ceil(lat / 3).astype(int) - 1) * 3
        west = np.floor(lon / 3).astype(int) * 3
        tiles = ((_tile_url(i, j), (south == i) & (west == j)) for i, j in sorted(set(zip(south, west))))
    else:
        tiles = ((source, slice(None)),)

    # Avoid directory listings and sidecar probes on the public bucket.
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="30"):
        for path, mask in tiles:
            try:
                with rasterio.open(path) as ds:
                    result[mask] = _sample(ds, lon[mask], lat[mask])
            except RasterioIOError as exc:
                if source != "auto":
                    raise
                warnings.warn(f"WorldCover unavailable for {path}, keeping default ground ({exc})")
    return result.reshape(n, n)


def _sample(ds, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    from rasterio.transform import rowcol
    from rasterio.windows import Window

    values = np.zeros(len(lat), dtype=np.uint8)
    if ds.crs is None or ds.crs.to_epsg() != 4326 or ds.count != 1 or ds.dtypes[0] != "uint8":
        raise ValueError("Expected a single-band uint8 WorldCover map in EPSG:4326")
    rows, cols = np.asarray(rowcol(ds.transform, lon, lat), dtype=int)
    valid = (rows >= 0) & (rows < ds.height) & (cols >= 0) & (cols < ds.width)
    if not valid.any():
        return values
    r, c = rows[valid], cols[valid]
    window = Window.from_slices((r.min(), r.max() + 1), (c.min(), c.max() + 1))
    data = ds.read(1, window=window, masked=True).filled(0)
    values[valid] = data[r - r.min(), c - c.min()]
    return values
