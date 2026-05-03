# Analisis Lokasi Optimal ATM - Jakarta Selatan

Aplikasi web berbasis Flask untuk analisis spasial penentuan lokasi optimal ATM di Jakarta Selatan menggunakan metode weighted scoring dan KMeans clustering.

## Fitur

- Dashboard interaktif dengan peta Leaflet.js
- Analisis grid 500m dengan 7 kriteria berbobot
- Klasifikasi lokasi: Sangat Sesuai / Cukup Sesuai / Kurang Sesuai
- Status ATM eksisting: Overload / Ideal / Under-utilized
- REST API untuk data grid, ATM, heatmap, dan statistik kecamatan

## Kriteria Penilaian

| Kriteria | Bobot |
|---|---|
| Kepadatan Nasabah | 30% |
| Jarak antar ATM | 25% |
| Panjang Jalan | 10% |
| SES Atas | 10% |
| Fasilitas Umum | 10% |
| Harga Tanah | 8% |
| Harga Properti | 7% |

## Instalasi

```bash
pip install uv
uv sync
```

## Menjalankan Aplikasi

```bash
uv run python app.py
```

Buka browser di `http://localhost:5000`

## API Endpoints

| Endpoint | Method | Deskripsi |
|---|---|---|
| `/api/summary` | GET | Ringkasan hasil analisis |
| `/api/grid` | GET | Data grid lokasi optimal |
| `/api/atm` | GET | Semua data ATM |
| `/api/atm/<status>` | GET | ATM berdasarkan status |
| `/api/heatmap-data` | GET | Data heatmap nasabah |
| `/api/kecamatan-stats` | GET | Statistik per kecamatan |
| `/api/analyze` | POST | Jalankan ulang analisis |
| `/api/health` | GET | Status aplikasi |

## Teknologi

- **Backend**: Flask, GeoPandas, Scikit-learn, Pandas
- **Frontend**: Leaflet.js, Chart.js
- **Analisis**: KMeans Clustering, MinMax Normalization, Spatial Join
