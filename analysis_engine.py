"""
Shared Analysis Engine
Analisis Spasial Lokasi Optimal ATM – Jakarta Selatan
Digunakan bersama oleh Flask API dan Streamlit App
"""

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, box
from sklearn.preprocessing import MinMaxScaler
from sklearn.cluster import KMeans
from scipy.spatial import cKDTree
from pyproj import Transformer
import warnings

warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# KONFIGURASI GLOBAL
# ─────────────────────────────────────────────
JAKSEL_BOUNDS = {
    "lat_min": -6.3750, "lat_max": -6.1780,
    "lon_min": 106.7500, "lon_max": 106.9000,
}
CENTER_JAKSEL = (-6.2700, 106.8250)
RANDOM_STATE  = 42

DEFAULT_WEIGHTS = {
    "nasabah":        0.30,
    "jarak_atm":      0.25,
    "panjang_jalan":  0.10,
    "ses_atas":       0.10,
    "fasilitas_umum": 0.10,
    "harga_tanah":    0.08,
    "harga_properti": 0.07,
}

ATM_OVERLOAD_RATIO   = 0.75
ATM_UNDERUTIL_RATIO  = 0.30

NASABAH_HOTSPOTS = [
    (-6.2200, 106.8317, 0.25, 0.008),
    (-6.2350, 106.8100, 0.15, 0.010),
    (-6.2430, 106.7990, 0.12, 0.012),
    (-6.2900, 106.8200, 0.10, 0.015),
    (-6.3100, 106.8450, 0.08, 0.015),
    (-6.2600, 106.7800, 0.07, 0.018),
    (-6.3300, 106.8100, 0.06, 0.018),
    (-6.2750, 106.8550, 0.05, 0.015),
    (-6.2150, 106.7850, 0.05, 0.015),
    (-6.2500, 106.8350, 0.07, 0.020),
]

ATM_CLUSTER_CENTERS = [
    (-6.2200, 106.8317, 80),
    (-6.2350, 106.8100, 60),
    (-6.2430, 106.7990, 50),
    (-6.2900, 106.8200, 30),
    (-6.3100, 106.8450, 25),
    (-6.2750, 106.8550, 20),
]

KECAMATAN_LIST = [
    "Setiabudi", "Mampang Prapatan", "Tebet", "Kebayoran Baru",
    "Kebayoran Lama", "Pesanggrahan", "Cilandak", "Pasar Minggu",
    "Jagakarsa", "Pancoran",
]

# ─────────────────────────────────────────────
# GENERATE DATA
# ─────────────────────────────────────────────

def _gen_nasabah(n_total=2500):
    np.random.seed(RANDOM_STATE)
    lats, lons = [], []
    for i, (lat, lon, prop, sigma) in enumerate(NASABAH_HOTSPOTS):
        rng = np.random.default_rng(i)
        n = int(n_total * prop)
        lats.extend(rng.normal(lat, sigma, n))
        lons.extend(rng.normal(lon, sigma, n))
    df = pd.DataFrame({"lat": lats, "lon": lons})
    df = df[
        df.lat.between(JAKSEL_BOUNDS["lat_min"], JAKSEL_BOUNDS["lat_max"]) &
        df.lon.between(JAKSEL_BOUNDS["lon_min"], JAKSEL_BOUNDS["lon_max"])
    ].reset_index(drop=True)
    return df


def _gen_atm():
    BANK = ["BCA", "BRI", "Mandiri", "BNI", "CIMB Niaga", "Danamon", "BTN"]
    records, atm_id = [], 1
    for center_lat, center_lon, n in ATM_CLUSTER_CENTERS:
        rng = np.random.default_rng(atm_id)
        lats = rng.normal(center_lat, 0.008, n)
        lons = rng.normal(center_lon, 0.008, n)
        kap  = rng.integers(500_000_000, 1_200_000_000, n)
        txn  = rng.integers(100, 900, n)
        saldo = rng.uniform(0.10, 0.90, n)
        for i in range(n):
            rasio = 1 - saldo[i]
            status = (
                "Overload"       if rasio > ATM_OVERLOAD_RATIO else
                "Under-utilized" if rasio < ATM_UNDERUTIL_RATIO else
                "Ideal"
            )
            records.append({
                "atm_id":          f"ATM-{atm_id:04d}",
                "bank":            rng.choice(BANK),
                "lat":             round(lats[i], 6),
                "lon":             round(lons[i], 6),
                "kecamatan":       KECAMATAN_LIST[atm_id % len(KECAMATAN_LIST)],
                "kapasitas_max":   int(kap[i]),
                "total_transaksi": int(txn[i]),
                "pct_saldo_akhir": round(saldo[i], 4),
                "rasio_pakai":     round(rasio, 4),
                "nasabah_radius":  int(rng.integers(10, 200)),
                "status":          status,
            })
            atm_id += 1

    # Benchmark ATM BCA Rasuna Said (sesuai dokumen)
    records.append({
        "atm_id": "ATM-BCA-RASUNA", "bank": "BCA",
        "lat": -6.2167, "lon": 106.8323,
        "kecamatan": "Setiabudi",
        "kapasitas_max": 800_000_000,
        "total_transaksi": 749, "pct_saldo_akhir": 0.716,
        "rasio_pakai": 0.284, "nasabah_radius": 120,
        "status": "Overload",
    })

    df = pd.DataFrame(records)
    return df[
        df.lat.between(JAKSEL_BOUNDS["lat_min"], JAKSEL_BOUNDS["lat_max"]) &
        df.lon.between(JAKSEL_BOUNDS["lon_min"], JAKSEL_BOUNDS["lon_max"])
    ].reset_index(drop=True)


def _gen_poi():
    def make(centers, poi_type, sigma, seed_off):
        rec = []
        for i, (lat, lon, n) in enumerate(centers):
            rng = np.random.default_rng(seed_off + i)
            for lat_v, lon_v in zip(rng.normal(lat, sigma, n), rng.normal(lon, sigma, n)):
                rec.append({"type": poi_type, "lat": lat_v, "lon": lon_v})
        return rec

    mall_c    = [(-6.2250,106.8180,5),(-6.2430,106.7980,4),(-6.2630,106.7870,3),(-6.3050,106.8420,3)]
    rs_c      = [(-6.2200,106.8317,8),(-6.2430,106.7990,6),(-6.2900,106.8200,5),(-6.3100,106.8450,4)]
    sekolah_c = [(-6.2200,106.8317,60),(-6.2430,106.7990,50),(-6.2900,106.8200,40),
                 (-6.3100,106.8450,35),(-6.2750,106.8550,30),(-6.2600,106.7800,30),
                 (-6.3300,106.8100,25),(-6.2150,106.7850,25),(-6.2500,106.8350,20)]
    pasar_c   = [(-6.2430,106.7990,6),(-6.3100,106.8450,5),(-6.2750,106.7800,4),(-6.3300,106.8100,4)]

    records = []
    records.extend(make(mall_c,    "Mall",        0.008, 200))
    records.extend(make(rs_c,      "Rumah Sakit", 0.010, 300))
    records.extend(make(sekolah_c, "Sekolah",     0.015, 400))
    records.extend(make(pasar_c,   "Pasar",       0.010, 500))

    df = pd.DataFrame(records)
    return df[
        df.lat.between(JAKSEL_BOUNDS["lat_min"], JAKSEL_BOUNDS["lat_max"]) &
        df.lon.between(JAKSEL_BOUNDS["lon_min"], JAKSEL_BOUNDS["lon_max"])
    ].reset_index(drop=True)


# ─────────────────────────────────────────────
# GRID & SCORING
# ─────────────────────────────────────────────

def _build_grid(grid_size_m=500):
    t2utm  = Transformer.from_crs("EPSG:4326", "EPSG:32748", always_xy=True)
    t2wgs  = Transformer.from_crs("EPSG:32748", "EPSG:4326", always_xy=True)
    x_min, y_min = t2utm.transform(JAKSEL_BOUNDS["lon_min"], JAKSEL_BOUNDS["lat_min"])
    x_max, y_max = t2utm.transform(JAKSEL_BOUNDS["lon_max"], JAKSEL_BOUNDS["lat_max"])
    cells, step = [], grid_size_m
    x = x_min
    while x < x_max:
        y = y_min
        while y < y_max:
            clon, clat = t2wgs.transform(x + step/2, y + step/2)
            cells.append({
                "geometry":     box(x, y, x+step, y+step),
                "centroid_lon": clon,
                "centroid_lat": clat,
            })
            y += step
        x += step
    gdf = gpd.GeoDataFrame(cells, crs="EPSG:32748").to_crs("EPSG:4326")
    gdf["grid_id"] = [f"GRID-{i+1:04d}" for i in range(len(gdf))]
    return gdf


def run_analysis(weights=None, grid_size_m=500, n_nasabah=2500):
    """
    Jalankan analisis spasial lengkap.
    Returns dict berisi semua GeoDataFrame dan statistik.
    """
    w = weights or DEFAULT_WEIGHTS

    # --- Data ---
    df_nasabah = _gen_nasabah(n_nasabah)
    df_atm     = _gen_atm()
    df_poi     = _gen_poi()

    gdf_nasabah = gpd.GeoDataFrame(df_nasabah,
        geometry=gpd.points_from_xy(df_nasabah.lon, df_nasabah.lat), crs="EPSG:4326")
    gdf_atm = gpd.GeoDataFrame(df_atm,
        geometry=gpd.points_from_xy(df_atm.lon, df_atm.lat), crs="EPSG:4326")
    gdf_poi = gpd.GeoDataFrame(df_poi,
        geometry=gpd.points_from_xy(df_poi.lon, df_poi.lat), crs="EPSG:4326")

    # --- Grid ---
    gdf_grid = _build_grid(grid_size_m)

    # Spatial join
    jn  = gpd.sjoin(gdf_nasabah, gdf_grid[["grid_id","geometry"]], how="inner", predicate="within")
    gdf_grid = gdf_grid.join(jn.groupby("grid_id").size().rename("jml_nasabah"), on="grid_id")

    jn2 = gpd.sjoin(gdf_atm, gdf_grid[["grid_id","geometry"]], how="inner", predicate="within")
    gdf_grid = gdf_grid.join(jn2.groupby("grid_id").size().rename("jml_atm"), on="grid_id")

    jn3 = gpd.sjoin(gdf_poi, gdf_grid[["grid_id","geometry"]], how="inner", predicate="within")
    if len(jn3):
        poi_grp = jn3.groupby(["grid_id","type"]).size().unstack(fill_value=0)
        poi_grp.columns = [f"jml_{c.lower().replace(' ','_')}" for c in poi_grp.columns]
        gdf_grid = gdf_grid.join(poi_grp, on="grid_id")

    for col in ["jml_nasabah","jml_atm","jml_mall","jml_rumah_sakit","jml_sekolah","jml_pasar"]:
        if col not in gdf_grid.columns: gdf_grid[col] = 0
        else: gdf_grid[col] = gdf_grid[col].fillna(0)

    gdf_grid["jml_faskes"] = (gdf_grid["jml_mall"] + gdf_grid["jml_rumah_sakit"] +
                               gdf_grid["jml_sekolah"] + gdf_grid["jml_pasar"])

    # Jarak ATM terdekat
    atm_xy  = np.array(list(zip(gdf_atm.geometry.x, gdf_atm.geometry.y)))
    grid_xy = np.array(list(zip(gdf_grid.centroid.x, gdf_grid.centroid.y)))
    dist, _ = cKDTree(atm_xy).query(grid_xy, k=1)
    gdf_grid["jarak_atm_m"] = dist * 111_000

    # CBD distance proxy
    cbd = Point(106.8317, -6.2200)
    gdf_grid["dist_cbd"] = gdf_grid.centroid.distance(cbd) * 111_000
    ses_score = np.clip(1 - gdf_grid["dist_cbd"] / gdf_grid["dist_cbd"].max(), 0, 1)

    np.random.seed(RANDOM_STATE)
    gdf_grid["panjang_jalan"]  = np.clip(200_000 - gdf_grid["dist_cbd"]*1.5 + np.random.normal(0, 10000, len(gdf_grid)), 10_000, 200_000)
    gdf_grid["harga_tanah"]    = np.clip(ses_score*8e9 + np.random.normal(0, 5e8, len(gdf_grid)), 1e8, 1.2e10)
    gdf_grid["harga_properti"] = np.clip(gdf_grid["harga_tanah"]*4.3 + np.random.normal(0, 2e9, len(gdf_grid)), 5e8, 5e10)
    gdf_grid["ses_atas"]       = (ses_score*8 + np.random.normal(0, 1, len(gdf_grid))).clip(0,16).round().astype(int)

    # Scoring
    feat_map = {
        "jml_nasabah": "nasabah", "jarak_atm_m": "jarak_atm",
        "panjang_jalan": "panjang_jalan", "ses_atas": "ses_atas",
        "jml_faskes": "fasilitas_umum", "harga_tanah": "harga_tanah",
        "harga_properti": "harga_properti",
    }
    X = gdf_grid[[c for c in feat_map]].values.astype(float)
    X_norm = MinMaxScaler().fit_transform(X)
    w_vec  = np.array([w[v] for v in feat_map.values()])
    gdf_grid["skor"] = X_norm.dot(w_vec)

    # KMeans clustering
    km = KMeans(n_clusters=3, random_state=RANDOM_STATE, n_init=10)
    gdf_grid["klaster"] = km.fit_predict(X_norm)
    avg = gdf_grid.groupby("klaster")["skor"].mean().sort_values(ascending=False)
    label_map = {avg.index[0]: "Sangat Sesuai", avg.index[1]: "Cukup Sesuai", avg.index[2]: "Kurang Sesuai"}
    gdf_grid["kategori"] = gdf_grid["klaster"].map(label_map)
    gdf_grid["rank"]     = gdf_grid["skor"].rank(ascending=False, method="min").astype(int)

    # ─── Summary statistics ───
    status_counts = df_atm["status"].value_counts().to_dict()
    kat_counts    = gdf_grid["kategori"].value_counts().to_dict()
    rank1         = gdf_grid.nsmallest(1, "rank").iloc[0]

    summary = {
        "total_nasabah":       len(df_nasabah),
        "total_atm":           len(df_atm),
        "total_grid":          len(gdf_grid),
        "atm_ideal":           status_counts.get("Ideal", 0),
        "atm_overload":        status_counts.get("Overload", 0),
        "atm_underutil":       status_counts.get("Under-utilized", 0),
        "grid_sangat_sesuai":  kat_counts.get("Sangat Sesuai", 0),
        "grid_cukup_sesuai":   kat_counts.get("Cukup Sesuai", 0),
        "grid_kurang_sesuai":  kat_counts.get("Kurang Sesuai", 0),
        "rank1_skor":          round(float(rank1["skor"]), 4),
        "rank1_nasabah":       int(rank1["jml_nasabah"]),
        "rank1_lat":           round(float(rank1["centroid_lat"]), 6),
        "rank1_lon":           round(float(rank1["centroid_lon"]), 6),
        "rank1_faskes":        int(rank1["jml_faskes"]),
        "rank1_jarak_atm":     round(float(rank1["jarak_atm_m"]), 1),
    }

    return {
        "gdf_grid":    gdf_grid,
        "gdf_atm":     gdf_atm,
        "df_nasabah":  df_nasabah,
        "df_atm":      df_atm,
        "df_poi":      df_poi,
        "summary":     summary,
    }


def get_top_grids(result, n=20):
    g = result["gdf_grid"].nsmallest(n, "rank")
    cols = ["grid_id","rank","skor","kategori","jml_nasabah","jml_atm",
            "jarak_atm_m","jml_faskes","harga_tanah","centroid_lat","centroid_lon"]
    return g[cols].copy()


def get_atm_by_status(result, status=None):
    df = result["df_atm"]
    if status:
        df = df[df["status"] == status]
    return df.copy()