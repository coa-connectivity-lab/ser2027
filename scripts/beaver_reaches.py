"""Beaver reach screen for the SER 2027 poster, v0.3.

How the open data behind the poster could feed a model for the European beaver
(Castor fiber). Beavers disappeared from Portugal around the end of the 15th
century. In May 2025 a young beaver from the Spanish population was filmed in
the Douro International Natural Park, near the mouth of the River Tormes: it
came back by itself (Rewilding Portugal, 2025, 2026).

The unit is the stream reach (HydroRIVERS v1.0), not the 100 m grid of the v6
bundle, because beavers live along water, disperse along it, and dams and dam
analogues are built on reaches. The logic follows the Beaver Restoration
Assessment Tool (BRAT; Macfarlane et al., 2017, Geomorphology 277, 72-99):
vegetation sets how many dams a reach could hold, and stream power and slope
set whether they would stay. Every input here is a global open layer, so the
screen crosses the border, which the v6 model does not.

PROVISIONAL. BRAT was calibrated on rivers in the United States; the thresholds
marked "provisional" below are the author's, pending Iberian studies (plan v0.3,
step 4). HydroRIVERS gives mean discharge only, so mean flow stands in for the
baseflow BRAT uses. This is a screen, not a prediction and not a site choice.

Run on its own to print the figures:  conda run -n coa python scripts/beaver_reaches.py
The poster imports it.
"""
import heapq
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union

CACHE = Path.home() / ".cache" / "coa-release-maps" / "beaver"
CACHE.mkdir(parents=True, exist_ok=True)
# Full HydroRIVERS v1.0 for Europe (reaches from 10 km² upstream area), not the 100 km² copy the poster draws
HYDRO_URL = "https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_eu_shp.zip"
HYDRO = CACHE / "hydrorivers_eu" / "HydroRIVERS_v10_eu_shp" / "HydroRIVERS_v10_eu.shp"
if not HYDRO.exists():
    HYDRO.parent.parent.mkdir(parents=True, exist_ok=True)
    zpath = HYDRO.parent.parent / "HydroRIVERS_v10_eu_shp.zip"
    urllib.request.urlretrieve(HYDRO_URL, zpath)
    subprocess.run(["unzip", "-o", "-q", str(zpath), "-d", str(HYDRO.parent.parent)], check=True)
STUDY = Path("/home/linda/Documents/myData/coa-eco-connectivity-data-v6/research/eco-connectivity/data/processed/"
             "study_area.gpkg")
CRS = 3763  # PT-TM06, metres; also the poster's plotting CRS

# Region: the v6 study area plus the Douro canyons to the north-east (Douro Internacional, Arribes del Duero),
# where the beaver records are. Longitude, latitude.
REGION_LL = (-7.6, 40.0, -6.05, 41.7)

WORLDCOVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N39W009_Map.tif"
GSW = "https://storage.googleapis.com/global-surface-water/downloads2021/seasonality/seasonality_10W_50Nv1_4_2021.tif"
DEM_TILES = [f"https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{lat}_00_{lon}_00_DEM/"
             f"Copernicus_DSM_COG_10_{lat}_00_{lon}_00_DEM.tif"
             for lat in ("N40", "N41") for lon in ("W008", "W007")]
GBIF_TAXON = 4409131  # Castor fiber Linnaeus, 1758 (GBIF backbone)

# Thresholds. Sourced ones first, then the provisional ones.
MAX_SLOPE = 0.23        # dams cannot be built above 23% slope (Macfarlane et al., 2017)
POWER_OK = 175          # W/m: baseflow stream power at which dams can be built (Macfarlane et al., 2017)
POWER_MAX = 190         # W/m: above this, dams are blown out (Macfarlane et al., 2017)
WOODY_BINS = [0.10, 0.25, 0.50, 0.75]  # provisional: share of trees and shrubs in the buffer -> score 0-4
MAX_Q = 5.0            # provisional: mean discharge (m³/s) above which a river is too big for beaver dams; beavers live in
                        # bank burrows there. Needed because much of the Douro here is not a river but a chain of hydropower
                        # reservoirs (Miranda, Picote, Bemposta, Aldeadávila, Saucelle; Almendra on the Tormes): the DEM is
                        # flat over the water, so slope and stream power read zero.
CONFLICT = 0.25         # provisional: share of cropland and built-up land within 100 m above which flooding is a conflict
CLASSES = ["none", "rare", "occasional", "frequent", "pervasive"]  # BRAT's class names, used here as ordered scores


def warp(src, name, res, resampling, dtype=None):
    """Warp remote rasters (one or more COGs) to EPSG:3763 over the region, cached locally."""
    path = CACHE / name
    if not path.exists():
        x0, y0, x1, y1 = region.bounds
        cmd = ["gdalwarp", "-q", "-t_srs", f"EPSG:{CRS}", "-te", str(x0), str(y0), str(x1), str(y1),
               "-tr", str(res), str(res), "-r", resampling, "-co", "COMPRESS=DEFLATE", "-multi"]
        if dtype:
            cmd += ["-ot", dtype]
        subprocess.run(cmd + [f"/vsicurl/{u}" for u in src] + [str(path)], check=True)
    return path


def fetch_json(url, name, data=None):
    path = CACHE / name
    if not path.exists():
        req = urllib.request.Request(url, data=data, headers={"User-Agent": "coa-ser2027-poster"})
        with urllib.request.urlopen(req, timeout=180) as r:
            path.write_bytes(r.read())
    return json.loads(path.read_text())


def shares(labels, raster, classes, n):
    """Per-label share of cells whose value is in `classes`."""
    lab = labels.ravel()
    keep = lab > 0
    hit = np.isin(raster.ravel(), classes)[keep]
    tot = np.bincount(lab[keep], minlength=n + 1)
    num = np.bincount(lab[keep], weights=hit, minlength=n + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (num / tot)[1:]


# ---------------------------------------------------------------------------
# Region and reaches
# ---------------------------------------------------------------------------
region = gpd.GeoSeries([box(*REGION_LL)], crs=4326).to_crs(CRS).iloc[0].envelope
study = gpd.read_file(STUDY, layer="study_area").to_crs(CRS)
reaches = gpd.read_file(HYDRO, bbox=REGION_LL).to_crs(CRS)
reaches = reaches[reaches.intersects(region)].clip(region).reset_index(drop=True)
reaches = reaches[reaches.geometry.length > 0].reset_index(drop=True)
reaches["label"] = np.arange(1, len(reaches) + 1)

# ---------------------------------------------------------------------------
# Rasters: land cover (20 m), elevation (30 m), surface-water seasonality (30 m)
# ---------------------------------------------------------------------------
wc_path = warp([WORLDCOVER], "worldcover_2021_20m_3763.tif", 20, "mode")
dem_path = warp(DEM_TILES, "copdem30_3763.tif", 30, "bilinear", "Float32")
gsw_path = warp([GSW], "gsw_seasonality_30m_3763.tif", 30, "near")

with rasterio.open(wc_path) as r:
    wc, wc_t, wc_shape = r.read(1), r.transform, r.shape
n = len(reaches)


def buffer_labels(dist):
    geoms = ((g, l) for g, l in zip(reaches.buffer(dist, cap_style="flat"), reaches.label))
    return rasterize(geoms, out_shape=wc_shape, transform=wc_t, fill=0, dtype="int32")


lab30, lab100 = buffer_labels(30), buffer_labels(100)
reaches["woody30"] = shares(lab30, wc, [10, 20], n)   # WorldCover 10 tree cover, 20 shrubland
reaches["woody100"] = shares(lab100, wc, [10, 20], n)
reaches["conflict100"] = shares(lab100, wc, [40, 50], n)  # 40 cropland, 50 built-up
del lab30, lab100, wc

# Slope: elevation at the two ends of each reach (lowest cell within 60 m, since the channel is the low point)
with rasterio.open(dem_path) as r:
    dem, dem_t = r.read(1), r.transform
    from scipy.ndimage import minimum_filter
    dem_low = minimum_filter(dem, size=5)


def z_at(points):
    rows, cols = rasterio.transform.rowcol(dem_t, [p.x for p in points], [p.y for p in points])
    rows = np.clip(rows, 0, dem.shape[0] - 1)
    cols = np.clip(cols, 0, dem.shape[1] - 1)
    return dem_low[rows, cols]


starts = [g.interpolate(0) for g in reaches.geometry]
ends = [g.interpolate(1, normalized=True) for g in reaches.geometry]
dz = np.abs(z_at(starts) - z_at(ends))
reaches["slope"] = dz / reaches.geometry.length.values
del dem, dem_low

# Permanent open water nearby (10 months or more in 2021), mostly reservoirs and the big rivers
with rasterio.open(gsw_path) as r:
    gsw, gsw_t = r.read(1), r.transform
lab_g = rasterize(((g, l) for g, l in zip(reaches.buffer(45, cap_style="flat"), reaches.label)), out_shape=gsw.shape,
                  transform=gsw_t, fill=0, dtype="int32")
perm = (gsw >= 10) & (gsw <= 12)
reaches["perm_water"] = np.bincount(lab_g.ravel(), weights=perm.ravel(), minlength=n + 1)[1:] > 0
del gsw, lab_g

# ---------------------------------------------------------------------------
# Capacity, BRAT-like
# ---------------------------------------------------------------------------
reaches["power"] = 1000 * 9.81 * reaches.DIS_AV_CMS * reaches.slope  # W/m, at mean flow (stand-in for baseflow)
veg30 = np.digitize(reaches.woody30, WOODY_BINS)
veg100 = np.digitize(reaches.woody100, WOODY_BINS)
veg = np.rint(0.6 * veg30 + 0.4 * veg100).astype(int)   # provisional weighting: the bank strip counts more
cap = veg.copy()
cap = np.where(reaches.power > POWER_OK, cap - 1, cap)
cap = np.where((reaches.power > POWER_MAX) | (reaches.slope > MAX_SLOPE) | (reaches.DIS_AV_CMS > MAX_Q), 0, cap)
reaches["veg"] = veg
reaches["capacity"] = np.clip(cap, 0, 4)
reaches["capacity_class"] = [CLASSES[c] for c in reaches.capacity]
# Dammed river: reaches lying mostly inside a reservoir mapped in OpenStreetMap (water=reservoir or
# landuse=reservoir), i.e. the impounded stretches behind the dams, not every river that holds water all year
x0, y0, x1, y1 = REGION_LL
q_res = (f'[out:json][timeout:180];(way["water"="reservoir"]({y0},{x0},{y1},{x1});'
         f'relation["water"="reservoir"]({y0},{x0},{y1},{x1});way["landuse"="reservoir"]({y0},{x0},{y1},{x1});'
         f'relation["landuse"="reservoir"]({y0},{x0},{y1},{x1}););out geom;')
res_json = fetch_json("https://overpass-api.de/api/interpreter", "osm_reservoirs.json",
                      data=urllib.parse.urlencode({"data": q_res}).encode())
res_polys = []
for e in res_json["elements"]:
    if e["type"] == "way" and len(e.get("geometry", [])) >= 4:
        res_polys.append(Polygon([(c["lon"], c["lat"]) for c in e["geometry"]]))
    elif e["type"] == "relation":
        outers = [LineString([(c["lon"], c["lat"]) for c in m["geometry"]]) for m in e.get("members", [])
                  if m.get("role") == "outer" and len(m.get("geometry", [])) >= 2]
        res_polys += list(polygonize(unary_union(outers)))
reservoirs = gpd.GeoDataFrame(geometry=res_polys, crs=4326).to_crs(CRS)
reservoirs = reservoirs[reservoirs.is_valid & (reservoirs.area > 0)]
res_union = reservoirs.buffer(30).union_all()
inside_len = reaches.geometry.intersection(res_union).length
reaches["reservoir"] = (inside_len / reaches.geometry.length) >= 0.5

# Water, not trees: the driest third of reaches by mean discharge, a proxy for streams that dry in summer
# (relative to this region; no Mediterranean threshold is published for HydroRIVERS)
dry_q = reaches.loc[~reaches.perm_water, "DIS_AV_CMS"].quantile(1 / 3)
reaches["dry"] = (reaches.DIS_AV_CMS <= dry_q) & ~reaches.perm_water

# ---------------------------------------------------------------------------
# Where the beaver is: GBIF records, generalised to 5 km before they reach a map
# ---------------------------------------------------------------------------
q = urllib.parse.urlencode({"taxonKey": GBIF_TAXON, "decimalLatitude": "39.5,42.5", "decimalLongitude": "-8,-4",
                            "hasCoordinate": "true", "occurrenceStatus": "PRESENT", "limit": 300})
gbif = fetch_json(f"https://api.gbif.org/v1/occurrence/search?{q}", "gbif_castor_fiber_west_iberia.json")
recs = pd.DataFrame([{k: r.get(k) for k in ("key", "countryCode", "eventDate", "decimalLatitude", "decimalLongitude",
                                            "license")} for r in gbif["results"]])
recs = gpd.GeoDataFrame(recs, geometry=gpd.points_from_xy(recs.decimalLongitude, recs.decimalLatitude),
                        crs=4326).to_crs(CRS)
recs = recs[recs.within(region)].reset_index(drop=True)
cells = gpd.GeoDataFrame(geometry=[box(x - x % 5000, y - y % 5000, x - x % 5000 + 5000, y - y % 5000 + 5000)
                                   for x, y in zip(recs.geometry.x, recs.geometry.y)], crs=CRS).drop_duplicates()
centre = Point(recs.geometry.x.median(), recs.geometry.y.median())
rec_spread_km = recs.distance(centre).max() / 1000
km_outside_study = study.union_all().distance(centre) / 1000

# ---------------------------------------------------------------------------
# Barriers: dams and weirs from OpenStreetMap, on the reaches they sit on
# ---------------------------------------------------------------------------
overpass = (f'[out:json][timeout:120];(way["waterway"~"^(dam|weir)$"]({y0},{x0},{y1},{x1});'
            f'node["waterway"~"^(dam|weir)$"]({y0},{x0},{y1},{x1}););out center tags;')
osm = fetch_json("https://overpass-api.de/api/interpreter", "osm_dams_weirs.json",
                 data=urllib.parse.urlencode({"data": overpass}).encode())
pts = [(e.get("center", e)["lon"], e.get("center", e)["lat"], e["tags"].get("waterway"), e["tags"].get("name", ""))
       for e in osm["elements"]]
barriers = gpd.GeoDataFrame(pd.DataFrame(pts, columns=["lon", "lat", "kind", "name"]),
                            geometry=gpd.points_from_xy([p[0] for p in pts], [p[1] for p in pts]), crs=4326).to_crs(CRS)
snap = gpd.sjoin_nearest(barriers, reaches[["label", "geometry"]], max_distance=150, how="inner")
dammed = set(snap.loc[snap.kind == "dam", "label"])
weired = set(snap.loc[snap.kind == "weir", "label"])
big_dams = barriers[(barriers.kind == "dam") & barriers.name.str.contains(
    "Bemposta|Aldead|Saucelle|Miranda|Picote|Almendra|Pocinho|Sabugal", regex=True)]

# ---------------------------------------------------------------------------
# Network distance from the records, along the rivers (both directions), with and without crossing a dam
# ---------------------------------------------------------------------------
by_id = dict(zip(reaches.HYRIV_ID, reaches.label))
nbrs = {l: [] for l in reaches.label}
for hid, nxt, l in zip(reaches.HYRIV_ID, reaches.NEXT_DOWN, reaches.label):
    if nxt in by_id:
        nbrs[l].append(by_id[nxt])
        nbrs[by_id[nxt]].append(l)
length = dict(zip(reaches.label, reaches.geometry.length / 1000))
src = int(reaches.loc[reaches.distance(centre).idxmin(), "label"])


def network_km(blocked=frozenset()):
    """Dijkstra from the source reach; a blocked reach can be reached but not passed."""
    dist = {src: 0.0}
    heap = [(0.0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, np.inf) or (u in blocked and u != src):
            continue
        for v in nbrs[u]:
            nd = d + length[v]
            if nd < dist.get(v, np.inf):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return reaches.label.map(dist)


reaches["net_km"] = network_km()
reaches["net_km_dam_free"] = network_km(frozenset(dammed))
reaches["dammed"] = reaches.label.isin(dammed)

# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------
reaches["km"] = reaches.geometry.length / 1000
in_pt = reaches.intersects(gpd.GeoSeries([b for b in study.geometry], crs=CRS).union_all())
holds = reaches.capacity >= 2                                 # occasional or better
front = holds & reaches.net_km_dam_free.notna()               # (b) reachable without crossing a dam
bda = holds & reaches.dry                                     # (c) trees enough for dams, too little water
bda_conflict = bda & (reaches.conflict100 > CONFLICT)

km_total = reaches.km.sum()
km_reservoir = reaches.loc[reaches.reservoir, "km"].sum()
km_big = reaches.loc[reaches.DIS_AV_CMS > MAX_Q, "km"].sum()
km_douro_res = reaches.loc[reaches.reservoir & (reaches.ORD_STRA >= 7), "km"].sum()
km_douro = reaches.loc[reaches.ORD_STRA >= 7, "km"].sum()
km_holds = reaches.loc[holds, "km"].sum()
km_by_class = reaches.groupby("capacity_class").km.sum().reindex(CLASSES).fillna(0)
km_front = reaches.loc[front, "km"].sum()
km_front_50 = reaches.loc[holds & (reaches.net_km <= 50), "km"].sum()
km_front_50_free = reaches.loc[front & (reaches.net_km_dam_free <= 50), "km"].sum()
km_dam_free_net = reaches.loc[reaches.net_km_dam_free.notna(), "km"].sum()
km_bda = reaches.loc[bda, "km"].sum()
km_bda_conflict = reaches.loc[bda_conflict, "km"].sum()
km_holds_study = reaches.loc[holds & in_pt, "km"].sum()
n_records, n_cells = len(recs), len(cells)
first_year = pd.to_datetime(recs.eventDate.str[:10]).dt.year.min()
n_dams, n_weirs = int((barriers.kind == "dam").sum()), int((barriers.kind == "weir").sum())

FIGURES = dict(reaches=n, km_total=km_total, km_reservoir=km_reservoir, km_big=km_big, km_douro_res=km_douro_res, km_douro=km_douro, km_holds=km_holds, km_front=km_front, km_dam_free_net=km_dam_free_net,
               km_front_50=km_front_50, km_front_50_free=km_front_50_free, km_bda=km_bda, km_bda_conflict=km_bda_conflict, km_holds_study=km_holds_study, dry_q=dry_q,
               n_records=n_records, n_cells=n_cells, first_year=first_year, rec_spread_km=rec_spread_km,
               km_outside_study=km_outside_study, n_dams=n_dams, n_weirs=n_weirs)

reaches.drop(columns=["label"]).to_file(CACHE / "beaver_reaches.gpkg", layer="reaches", driver="GPKG")

if __name__ == "__main__":
    print(km_by_class.round(0).to_string())
    for k, v in FIGURES.items():
        print(f"{k}: {v:.3f}" if isinstance(v, float) else f"{k}: {v}")
    print("big dams:", big_dams.name.tolist())
    print("licences:", recs.license.value_counts().to_dict())
