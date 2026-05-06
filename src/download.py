"""
Data download module for EHAI Ethiopia project.
Downloads all required datasets; all functions are idempotent (skip if file exists).
"""

import gzip
import json
import os
import shutil
from pathlib import Path
from zipfile import ZipFile

import requests
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HUMDATA_API = "https://data.humdata.org/api/3/action/package_show"
CHUNK_SIZE = 65536

# Direct confirmed URLs (from HUMDATA CKAN API inspection)
ADMIN_URL = (
    "https://data.humdata.org/dataset/cb58fa1f-687d-4cac-81a7-655ab1efb2d0/"
    "resource/274872ef-5add-48f4-95a4-5ce162af7f3f/download/eth_admin_boundaries.shp.zip"
)
WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/Population/"
    "Global_2000_2020_1km/2020/ETH/eth_ppp_2020_1km_Aggregated.tif"
)

# Overpass API endpoint for full OSM health facilities
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_QUERY = """
[out:json][timeout:180];
area["ISO3166-1"="ET"]->.ethiopia;
(
  node["amenity"~"^(hospital|clinic|doctors|pharmacy|dentist)$"](area.ethiopia);
  node["healthcare"~"^(hospital|clinic|centre|health_post|doctor|pharmacy|dentist)$"](area.ethiopia);
);
out body;
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _download_file(url: str, dest_path: Path, session: requests.Session = None) -> None:
    """Stream-download url -> dest_path with a progress bar."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists():
        print(f"[SKIP] {dest_path.name} already exists")
        return
    client = session or requests.Session()
    resp = client.get(url, stream=True, timeout=300,
                      headers={"User-Agent": "EHAI-Ethiopia/1.0"})
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    print(f"[DOWN] {dest_path.name}  ({total / 1e6:.1f} MB)")
    with open(dest_path, "wb") as f, tqdm(total=total, unit="B", unit_scale=True,
                                           unit_divisor=1024, desc=dest_path.name) as bar:
        for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
            f.write(chunk)
            bar.update(len(chunk))


def _decompress_gz(gz_path: Path, out_path: Path) -> None:
    """Decompress a .tif.gz -> .tif and remove the archive."""
    print(f"[DECOMP] {gz_path.name} -> {out_path.name}")
    with gzip.open(gz_path, "rb") as f_in, open(out_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    gz_path.unlink()


def _unzip_first_matching(zip_path: Path, extract_dir: Path,
                           extensions: tuple = (".geojson", ".shp")) -> Path:
    """
    Unzip archive and return path to the first file matching one of the extensions.
    Extracts all contents to extract_dir.
    """
    print(f"[UNZIP] {zip_path.name} -> {extract_dir.name}/")
    with ZipFile(zip_path) as z:
        z.extractall(extract_dir)
        names = z.namelist()

    zip_path.unlink()

    for ext in extensions:
        candidates = [extract_dir / n for n in names if n.lower().endswith(ext) and "__MACOSX" not in n]
        if candidates:
            return candidates[0]
    raise FileNotFoundError(f"No {extensions} file found in zip. Contents: {names}")


# ---------------------------------------------------------------------------
# Download functions
# ---------------------------------------------------------------------------

def download_viirs_ntl(output_path: Path = None) -> Path:
    """
    Download VIIRS NTL raster for Ethiopia.

    Priority:
      1. NOAA EOG authenticated download (NOAA_USERNAME / NOAA_PASSWORD in .env)
      2. Raises RuntimeError with manual download instructions

    The HUMDATA ICPAC package only exposes a WCS endpoint (not a direct .tif),
    so NOAA EOG is the primary source.
    """
    if output_path is None:
        output_path = RAW_DIR / "ethiopia_ntl_viirs.tif"
    output_path = Path(output_path)

    if output_path.exists():
        print(f"[SKIP] {output_path.name} already exists ({output_path.stat().st_size / 1e6:.0f} MB)")
        return output_path

    # --- NOAA EOG with credentials ---
    noaa_user = os.getenv("NOAA_USERNAME", "")
    noaa_pass = os.getenv("NOAA_PASSWORD", "")
    if noaa_user and noaa_pass:
        try:
            print("[VIIRS] Trying NOAA EOG authenticated download...")
            # Annual VNL v2.1 for Africa 2022
            noaa_url = (
                "https://eogdata.mines.edu/nighttime_light/annual/v21/2022/"
                "VNL_v21_npp_2022_global_vcmslcfg_c202303062300.average_masked.tif.gz"
            )
            session = requests.Session()
            session.auth = (noaa_user, noaa_pass)
            gz_path = RAW_DIR / "ethiopia_ntl_viirs.tif.gz"
            _download_file(noaa_url, gz_path, session=session)
            _decompress_gz(gz_path, output_path)
            print("[VIIRS] Downloaded from NOAA EOG")
            return output_path
        except Exception as e:
            print(f"[VIIRS] NOAA EOG failed: {e}")

    # --- Manual instructions ---
    raise RuntimeError(
        "\n"
        "=" * 65 + "\n"
        "VIIRS MANUAL DOWNLOAD REQUIRED\n"
        "=" * 65 + "\n"
        "Automated download requires a free NOAA account.\n\n"
        "OPTION A — HUMDATA (try first, no account):\n"
        "  1. Visit: https://data.humdata.org/dataset/icpac-geonode-ethiopia-nighttime-light\n"
        "  2. Look for any .tif download link on that page\n"
        "  3. Save as:\n"
        f"     {output_path}\n\n"
        "OPTION B — NOAA EOG (free account, fastest):\n"
        "  1. Register free at: https://eogdata.mines.edu/products/vnl/\n"
        "  2. Add your credentials to a .env file in the project root:\n"
        "       NOAA_USERNAME=your@email.com\n"
        "       NOAA_PASSWORD=yourpassword\n"
        "  3. Re-run: py -3.11 run_pipeline.py\n\n"
        "OPTION C — Direct NOAA browser download:\n"
        "  Visit: https://eogdata.mines.edu/nighttime_light/annual/v21/2022/\n"
        "  Download: VNL_v21_npp_2022_global_vcmslcfg_c202303062300.average_masked.tif.gz\n"
        "  Then run in Python:\n"
        "    import gzip, shutil\n"
        "    with gzip.open('...tif.gz','rb') as i, open('ethiopia_ntl_viirs.tif','wb') as o:\n"
        "        shutil.copyfileobj(i, o)\n"
        f"  Save the .tif to: {output_path}\n"
        "=" * 65
    )


def download_health_facilities(output_path: Path = None) -> Path:
    """
    Download Ethiopia health facilities via Overpass API (full OSM dataset, ~5,000+ facilities).
    Falls back to HOTOSM HUMDATA export if Overpass fails.
    """
    if output_path is None:
        output_path = RAW_DIR / "eth_health_facilities.geojson"
    output_path = Path(output_path)

    if output_path.exists():
        import json as _json
        size = output_path.stat().st_size
        # Re-download if file is suspiciously small (< 500KB = likely stub)
        if size > 500_000:
            print(f"[SKIP] {output_path.name} already exists ({size / 1e6:.1f} MB)")
            return output_path
        print(f"[WARN] {output_path.name} exists but is small ({size / 1024:.0f} KB) — re-downloading")
        output_path.unlink()

    # --- Primary: Overpass API (full OSM coverage) ---
    try:
        print("[FACILITIES] Querying Overpass API for full OSM health facilities...")
        resp = requests.post(
            OVERPASS_URL,
            data={"data": OVERPASS_QUERY},
            timeout=200,
            headers={"User-Agent": "EHAI-Ethiopia/1.0"},
        )
        resp.raise_for_status()
        osm = resp.json()
        elements = osm.get("elements", [])
        print(f"[FACILITIES] Overpass returned {len(elements)} features")

        # Convert to GeoJSON
        features = []
        for el in elements:
            if el.get("type") != "node":
                continue
            lat, lon = el.get("lat"), el.get("lon")
            if lat is None or lon is None:
                continue
            props = el.get("tags", {})
            props["osm_id"] = el.get("id")
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": props,
            })

        geojson = {"type": "FeatureCollection", "features": features}
        with open(output_path, "w", encoding="utf-8") as f:
            import json as _json
            _json.dump(geojson, f)
        print(f"[FACILITIES] Saved {len(features)} facilities to {output_path.name}")
        return output_path

    except Exception as e:
        print(f"[FACILITIES] Overpass failed: {e}. Trying HOTOSM HUMDATA fallback...")

    # --- Fallback: HOTOSM HUMDATA zip ---
    try:
        hotosm_url = (
            "https://s3.dualstack.us-east-1.amazonaws.com/production-raw-data-api/"
            "ISO3/ETH/health_facilities/points/hotosm_eth_health_facilities_points_geojson.zip"
        )
        zip_path = RAW_DIR / "eth_health_facilities_points.zip"
        if zip_path.exists():
            zip_path.unlink()
        _download_file(hotosm_url, zip_path)
        result = _unzip_first_matching(zip_path, RAW_DIR, extensions=(".geojson",))
        if result != output_path:
            result.rename(output_path)
        print(f"[FACILITIES] HOTOSM fallback saved to {output_path.name}")
        return output_path
    except Exception as e2:
        raise RuntimeError(f"All facility download methods failed.\nOverpass: {e}\nHOTOSM: {e2}")


def download_worldpop(output_path: Path = None, dataset: str = "total") -> Path:
    """Download WorldPop 2020 1km population raster for Ethiopia."""
    if output_path is None:
        output_path = RAW_DIR / "eth_worldpop_2020.tif"
    output_path = Path(output_path)
    _download_file(WORLDPOP_URL, output_path)
    print("[WORLDPOP] Done")
    return output_path


def download_admin_boundaries(output_path: Path = None) -> Path:
    """Download Ethiopia Admin boundaries shapefile from OCHA COD-AB."""
    if output_path is None:
        output_path = RAW_DIR / "eth_admin_boundaries"
    output_path = Path(output_path)

    # Check if already extracted
    shp_files = list(RAW_DIR.glob("**/*.shp"))
    if shp_files:
        print(f"[SKIP] Admin shapefiles already exist ({len(shp_files)} .shp files)")
        return shp_files[0]

    print("[ADMIN] Downloading Ethiopia COD-AB boundaries (shapefile)...")
    zip_path = RAW_DIR / "eth_admin_boundaries.shp.zip"
    _download_file(ADMIN_URL, zip_path)
    result = _unzip_first_matching(zip_path, RAW_DIR, extensions=(".shp",))
    print(f"[ADMIN] Extracted: {result.name}")
    return result


def download_all() -> dict:
    """Download all required datasets. Returns dict of output paths."""
    print("\n" + "=" * 55)
    print("EHAI Ethiopia -- Downloading all datasets")
    print("=" * 55 + "\n")

    results = {}

    for name, fn in [
        ("health_facilities", download_health_facilities),
        ("worldpop", download_worldpop),
        ("admin_boundaries", download_admin_boundaries),
        ("viirs_ntl", download_viirs_ntl),
    ]:
        try:
            results[name] = fn()
            print()
        except RuntimeError as e:
            print(f"\n[WARNING] {name}:\n{e}\n")
            results[name] = None

    print("\n" + "=" * 55)
    print("Download summary:")
    for name, path in results.items():
        if path and Path(str(path)).exists():
            size = Path(str(path)).stat().st_size / 1e6
            print(f"  OK    {name:<25} {size:.1f} MB")
        else:
            print(f"  MISS  {name}")
    print("=" * 55 + "\n")
    return results


if __name__ == "__main__":
    download_all()
