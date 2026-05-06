"""
Raster processing utilities for EHAI Ethiopia.

CRS convention: all spatial operations use EPSG:32637 (WGS84 / UTM Zone 37N).
Data arrives as EPSG:4326 -> reproject to 32637 -> reproject back to 4326 for display only.
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.warp import calculate_default_transform, reproject
from rasterio.windows import from_bounds
from rasterstats import zonal_stats

# Ethiopia bounding box in EPSG:4326 with a small buffer
ETHIOPIA_BBOX = (32.5, 2.5, 48.5, 15.5)  # (west, south, east, north)
TARGET_EPSG = 32637
WGS84_EPSG = 4326


# ---------------------------------------------------------------------------
# Raster clip & reproject
# ---------------------------------------------------------------------------

def clip_raster_to_ethiopia(input_path: str, output_path: str) -> None:
    """
    Windowed-read clip of any raster to the Ethiopia bounding box.
    NEVER loads the full global raster into memory.
    """
    west, south, east, north = ETHIOPIA_BBOX
    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.exists():
        print(f"[SKIP] {output_path.name} already clipped")
        return

    print(f"[CLIP] {input_path.name} -> {output_path.name}")
    with rasterio.open(input_path) as src:
        window = from_bounds(west, south, east, north, src.transform)
        data = src.read(1, window=window)
        transform = src.window_transform(window)
        meta = src.meta.copy()
        meta.update({
            "driver": "GTiff",
            "height": int(window.height),
            "width": int(window.width),
            "transform": transform,
            "compress": "lzw",
        })

    with rasterio.open(output_path, "w", **meta) as dst:
        dst.write(data, 1)
    print(f"[CLIP] Done: {data.shape[1]}×{data.shape[0]} pixels")


def reproject_raster(input_path: str, output_path: str, target_epsg: int = TARGET_EPSG) -> None:
    """Reproject raster from its native CRS to target_epsg (default EPSG:32637)."""
    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.exists():
        print(f"[SKIP] {output_path.name} already reprojected")
        return

    print(f"[REPROJ] {input_path.name} -> EPSG:{target_epsg}")
    dst_crs = CRS.from_epsg(target_epsg)

    with rasterio.open(input_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, dst_crs, src.width, src.height, *src.bounds
        )
        meta = src.meta.copy()
        meta.update({
            "crs": dst_crs,
            "transform": transform,
            "width": width,
            "height": height,
            "driver": "GTiff",
            "compress": "lzw",
        })

        with rasterio.open(output_path, "w", **meta) as dst:
            for i in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, i),
                    destination=rasterio.band(dst, i),
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=dst_crs,
                    resampling=Resampling.bilinear,
                )
    print(f"[REPROJ] Done: {width}×{height} pixels, CRS EPSG:{target_epsg}")


def prepare_ntl_raster(
    raw_ntl_path: str,
    clipped_path: str,
    reprojected_path: str,
) -> str:
    """
    Full pipeline: clip global/large NTL raster -> clip to Ethiopia -> reproject to EPSG:32637.
    Returns the path to the final reprojected raster ready for extraction.
    """
    clip_raster_to_ethiopia(raw_ntl_path, clipped_path)
    reproject_raster(clipped_path, reprojected_path, target_epsg=TARGET_EPSG)
    return reprojected_path


def prepare_worldpop_raster(
    raw_worldpop_path: str,
    reprojected_path: str,
) -> str:
    """Reproject WorldPop raster to EPSG:32637 (it is already clipped to Ethiopia)."""
    reproject_raster(raw_worldpop_path, reprojected_path, target_epsg=TARGET_EPSG)
    return reprojected_path


# ---------------------------------------------------------------------------
# Facility NTL extraction
# ---------------------------------------------------------------------------

def extract_ntl_at_facilities(
    facilities_gdf: gpd.GeoDataFrame,
    ntl_raster_path: str,
    buffer_m: int = 500,
) -> gpd.GeoDataFrame:
    """
    Extract VIIRS NTL statistics within buffer_m metres of each facility.
    Raster and GeoDataFrame MUST both be in EPSG:32637.

    Returns GeoDataFrame with columns: ntl_mean, ntl_max, ntl_pixel_count.
    """
    assert facilities_gdf.crs is not None, "facilities_gdf has no CRS"
    assert facilities_gdf.crs.to_epsg() == TARGET_EPSG, (
        f"Expected EPSG:{TARGET_EPSG}, got EPSG:{facilities_gdf.crs.to_epsg()}. "
        "Reproject facilities before calling this function."
    )

    print(f"[NTL] Extracting NTL at {len(facilities_gdf)} facilities (buffer={buffer_m}m)...")
    buffers = facilities_gdf.geometry.buffer(buffer_m)

    stats = zonal_stats(
        buffers,
        str(ntl_raster_path),
        stats=["mean", "max", "count"],
        all_touched=True,
        geojson_out=False,
    )

    result = facilities_gdf.copy()
    result["ntl_mean"] = [float(s.get("mean") or 0.0) for s in stats]
    result["ntl_max"] = [float(s.get("max") or 0.0) for s in stats]
    result["ntl_pixel_count"] = [int(s.get("count") or 0) for s in stats]

    n_nonzero = (result["ntl_mean"] > 0).sum()
    print(f"[NTL] Done. {n_nonzero}/{len(result)} facilities have NTL > 0")
    return result


# ---------------------------------------------------------------------------
# Population catchment extraction
# ---------------------------------------------------------------------------

def extract_population_in_catchment(
    facilities_gdf: gpd.GeoDataFrame,
    worldpop_raster_path: str,
    buffer_m: int = 5000,
) -> gpd.GeoDataFrame:
    """
    Extract WorldPop population sum within buffer_m metres of each facility.
    Raster and GeoDataFrame MUST both be in EPSG:32637.

    Returns GeoDataFrame with column: pop_catchment.
    """
    assert facilities_gdf.crs is not None, "facilities_gdf has no CRS"
    assert facilities_gdf.crs.to_epsg() == TARGET_EPSG, (
        f"Expected EPSG:{TARGET_EPSG}, got EPSG:{facilities_gdf.crs.to_epsg()}"
    )

    print(f"[POP] Extracting population catchment at {len(facilities_gdf)} facilities (buffer={buffer_m}m)...")
    buffers = facilities_gdf.geometry.buffer(buffer_m)

    stats = zonal_stats(
        buffers,
        str(worldpop_raster_path),
        stats=["sum"],
        all_touched=True,
        geojson_out=False,
    )

    result = facilities_gdf.copy()
    result["pop_catchment"] = [float(s.get("sum") or 0.0) for s in stats]

    total_pop = result["pop_catchment"].sum()
    print(f"[POP] Done. Total catchment population: {total_pop / 1e6:.2f}M")
    return result


# ---------------------------------------------------------------------------
# Woreda-level population extraction (true denominator for pop-at-risk)
# ---------------------------------------------------------------------------

def extract_woreda_population(
    woreda_gdf: gpd.GeoDataFrame,
    worldpop_raster_path: str,
) -> gpd.GeoDataFrame:
    """
    Extract total WorldPop population for each WOREDA POLYGON (not facility buffer).
    This gives the true population denominator: every person in a woreda with no
    Well-lit facility is at risk, regardless of whether a dark facility exists there.

    Raster and GeoDataFrame MUST both be in EPSG:32637.
    Returns GeoDataFrame with added column: woreda_pop_total.
    """
    assert woreda_gdf.crs is not None, "woreda_gdf has no CRS"
    assert woreda_gdf.crs.to_epsg() == TARGET_EPSG, (
        f"Expected EPSG:{TARGET_EPSG}, got EPSG:{woreda_gdf.crs.to_epsg()}"
    )

    print(f"[POP] Extracting woreda-level population for {len(woreda_gdf)} woreda polygons...")
    stats = zonal_stats(
        woreda_gdf,
        str(worldpop_raster_path),
        stats=["sum"],
        all_touched=True,
        geojson_out=False,
    )

    result = woreda_gdf.copy()
    result["woreda_pop_total"] = [
        max(0.0, float(s.get("sum") or 0.0)) for s in stats
    ]
    total = result["woreda_pop_total"].sum()
    print(f"[POP] Total woreda population: {total / 1e6:.2f}M across {len(result)} woredas")
    return result


# ---------------------------------------------------------------------------
# Raster info helper
# ---------------------------------------------------------------------------

def raster_info(raster_path: str) -> dict:
    """Return basic metadata dict for a raster file."""
    with rasterio.open(raster_path) as src:
        data = src.read(1)
        valid = data[data != src.nodata] if src.nodata is not None else data.flatten()
        return {
            "path": str(raster_path),
            "crs": str(src.crs),
            "epsg": src.crs.to_epsg(),
            "width": src.width,
            "height": src.height,
            "bounds": dict(src.bounds._asdict()),
            "nodata": src.nodata,
            "min": float(np.nanmin(valid)) if len(valid) > 0 else None,
            "max": float(np.nanmax(valid)) if len(valid) > 0 else None,
            "mean": float(np.nanmean(valid)) if len(valid) > 0 else None,
        }
