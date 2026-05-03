"""
Flask REST API — Analisis Lokasi Optimal ATM Jakarta Selatan
Endpoints:
  GET  /                    → Dashboard HTML
  GET  /api/summary         → Statistik ringkasan
  GET  /api/grid?top=20     → Top grid kesesuaian (JSON)
  GET  /api/atm             → Semua ATM existing (JSON)
  GET  /api/atm/<status>    → ATM filtered by status
  GET  /api/heatmap-data    → Data nasabah untuk heatmap
  POST /api/analyze         → Jalankan analisis dengan bobot custom
  GET  /api/kecamatan-stats → Statistik per kecamatan
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flask import Flask, jsonify, request, render_template_string
from analysis_engine import run_analysis, get_top_grids, get_atm_by_status, DEFAULT_WEIGHTS
import pandas as pd

app = Flask(__name__)

# ─── Cache hasil analisis ───────────────────────────────────────────────────
_cache = {}

def get_result():
    if "default" not in _cache:
        print("⏳ Menjalankan analisis spasial...")
        _cache["default"] = run_analysis()
        print("✅ Analisis selesai.")
    return _cache["default"]


# ─── DASHBOARD HTML ─────────────────────────────────────────────────────────
DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>ATM Lokasi Optimal – Jakarta Selatan</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
  <style>
    *{box-sizing:border-box;margin:0;padding:0}
    body{font-family:'Inter',sans-serif;background:#0f1117;color:#e2e8f0;min-height:100vh}
    header{background:linear-gradient(135deg,#1a1f35 0%,#16213e 100%);
           padding:20px 32px;border-bottom:1px solid #2d3748;
           display:flex;align-items:center;gap:16px}
    header h1{font-size:20px;font-weight:700;color:#f7fafc}
    header span{font-size:13px;color:#718096;margin-top:4px;display:block}
    .badge{background:#3182ce;color:#fff;font-size:11px;padding:3px 8px;
           border-radius:12px;font-weight:600}
    .container{padding:24px 32px;max-width:1400px;margin:0 auto}
    .kpi-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;margin-bottom:28px}
    .kpi{background:#1a202c;border:1px solid #2d3748;border-radius:12px;padding:20px;
         position:relative;overflow:hidden;transition:transform .2s}
    .kpi:hover{transform:translateY(-2px)}
    .kpi::before{content:'';position:absolute;top:0;left:0;right:0;height:3px}
    .kpi.blue::before{background:#3182ce} .kpi.green::before{background:#38a169}
    .kpi.red::before{background:#e53e3e}  .kpi.yellow::before{background:#d69e2e}
    .kpi.purple::before{background:#805ad5}
    .kpi-val{font-size:28px;font-weight:700;color:#f7fafc;line-height:1}
    .kpi-lbl{font-size:12px;color:#718096;margin-top:6px}
    .kpi-sub{font-size:11px;color:#4a5568;margin-top:4px}
    .grid-2{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:20px}
    .panel{background:#1a202c;border:1px solid #2d3748;border-radius:12px;overflow:hidden}
    .panel-hd{padding:16px 20px;border-bottom:1px solid #2d3748;
              font-size:14px;font-weight:600;display:flex;align-items:center;gap:8px}
    .panel-body{padding:16px}
    #map{height:420px;border-radius:0 0 12px 12px}
    table{width:100%;border-collapse:collapse;font-size:12px}
    th{background:#2d3748;color:#a0aec0;padding:10px 12px;text-align:left;
       font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.5px}
    td{padding:9px 12px;border-bottom:1px solid #2d3748;color:#e2e8f0}
    tr:last-child td{border-bottom:none}
    tr:hover td{background:#2d3748}
    .badge-status{padding:3px 8px;border-radius:10px;font-size:10px;font-weight:600}
    .badge-ideal{background:#276749;color:#9ae6b4}
    .badge-overload{background:#742a2a;color:#fc8181}
    .badge-under{background:#744210;color:#fbd38d}
    .badge-sangat{background:#22543d;color:#9ae6b4}
    .badge-cukup{background:#744210;color:#fbd38d}
    .badge-kurang{background:#742a2a;color:#fc8181}
    .api-box{background:#0d1117;border:1px solid #2d3748;border-radius:8px;
             padding:12px 16px;font-family:monospace;font-size:12px;color:#68d391;margin-top:8px}
    .api-box span{color:#63b3ed}
    .loading{text-align:center;padding:40px;color:#718096}
    .tabs{display:flex;gap:4px;padding:12px 20px 0;border-bottom:1px solid #2d3748}
    .tab{padding:8px 16px;border-radius:8px 8px 0 0;cursor:pointer;font-size:13px;
         border:1px solid transparent;color:#718096;transition:all .2s}
    .tab.active{background:#2d3748;color:#f7fafc;border-color:#2d3748}
    .tab-content{display:none} .tab-content.active{display:block}
    .chart-bar{display:flex;align-items:center;gap:10px;margin:8px 0}
    .bar-label{width:120px;font-size:12px;color:#a0aec0;text-align:right;flex-shrink:0}
    .bar-track{flex:1;background:#2d3748;border-radius:4px;height:20px;overflow:hidden}
    .bar-fill{height:100%;border-radius:4px;transition:width 1s ease;display:flex;align-items:center;padding-left:8px;font-size:11px;color:#fff;font-weight:600}
    footer{text-align:center;padding:24px;color:#4a5568;font-size:12px;
           border-top:1px solid #2d3748;margin-top:24px}
  </style>
</head>
<body>

<header>
  <div>
    <h1>🗺 Analisis Lokasi Optimal ATM</h1>
    <span>Kota Administrasi Jakarta Selatan · Spatial Clustering + Multi-Criteria Overlay</span>
  </div>
  <span class="badge" style="margin-left:auto">Flask API v1.0</span>
</header>

<div class="container">

  <!-- KPI Row -->
  <div class="kpi-row" id="kpi-row">
    <div class="loading">⏳ Memuat data analisis...</div>
  </div>

  <!-- Map + Top Grids -->
  <div class="grid-2">
    <div class="panel" style="grid-column:1/2">
      <div class="panel-hd">🗺 Peta Interaktif</div>
      <div id="map"></div>
    </div>

    <div class="panel" style="grid-column:2/3">
      <div class="tabs">
        <div class="tab active" onclick="switchTab('grid')">Top Lokasi</div>
        <div class="tab" onclick="switchTab('atm')">ATM Existing</div>
        <div class="tab" onclick="switchTab('api')">API Endpoints</div>
      </div>
      <div class="tab-content active" id="tab-grid">
        <table id="tbl-grid">
          <thead><tr><th>#</th><th>Grid ID</th><th>Kategori</th><th>Skor</th>
            <th>Nasabah</th><th>Faskes</th></tr></thead>
          <tbody><tr><td colspan="6" class="loading">Memuat...</td></tr></tbody>
        </table>
      </div>
      <div class="tab-content" id="tab-atm">
        <table id="tbl-atm">
          <thead><tr><th>Bank</th><th>Status</th><th>Transaksi</th><th>Rasio</th></tr></thead>
          <tbody><tr><td colspan="4" class="loading">Memuat...</td></tr></tbody>
        </table>
      </div>
      <div class="tab-content" id="tab-api">
        <div style="padding:16px">
          <p style="color:#a0aec0;font-size:13px;margin-bottom:12px">Endpoint REST API tersedia:</p>
          <div class="api-box"><span>GET</span> /api/summary</div>
          <div class="api-box"><span>GET</span> /api/grid?top=20</div>
          <div class="api-box"><span>GET</span> /api/atm</div>
          <div class="api-box"><span>GET</span> /api/atm/Overload</div>
          <div class="api-box"><span>GET</span> /api/atm/Ideal</div>
          <div class="api-box"><span>GET</span> /api/heatmap-data</div>
          <div class="api-box"><span>GET</span> /api/kecamatan-stats</div>
          <div class="api-box"><span>POST</span> /api/analyze  <br><span style="color:#718096">body: {"weights": {"nasabah": 0.3, ...}}</span></div>
        </div>
      </div>
    </div>
  </div>

  <!-- Chart: Distribusi -->
  <div class="panel" style="margin-top:20px">
    <div class="panel-hd">📊 Distribusi Kesesuaian & Status ATM</div>
    <div class="panel-body" id="charts-row" style="display:grid;grid-template-columns:1fr 1fr;gap:24px"></div>
  </div>

</div>

<footer>
  Analisis Spasial ATM Jakarta Selatan · Ghinaa Hanuun Putri Utomo ·
  Spatial Clustering + Heatmap + Multi-Criteria Overlay
</footer>

<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
// ── Map ──────────────────────────────────────────────────────────────
const map = L.map('map').setView([-6.27, 106.825], 12);
L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
  {attribution:'© CartoDB',maxZoom:18}).addTo(map);

const COLOR = {
  'Sangat Sesuai':'#38a169','Cukup Sesuai':'#d69e2e','Kurang Sesuai':'#e53e3e',
  'Ideal':'#63b3ed','Overload':'#fc8181','Under-utilized':'#f6ad55'
};

// ── KPI ──────────────────────────────────────────────────────────────
fetch('/api/summary').then(r=>r.json()).then(d=>{
  const kpis = [
    {val:d.total_nasabah.toLocaleString(), lbl:'Total Nasabah',     sub:'Data titik nasabah', cls:'blue'},
    {val:d.total_atm,                      lbl:'ATM Existing',      sub:`${d.atm_overload} Overload`, cls:'red'},
    {val:d.total_grid,                     lbl:'Grid Dianalisis',   sub:`${d.grid_sangat_sesuai} Sangat Sesuai`, cls:'green'},
    {val:d.rank1_skor,                     lbl:'Skor Rank 1',       sub:'Lokasi paling optimal', cls:'purple'},
    {val:d.rank1_nasabah,                  lbl:'Nasabah Rank 1',    sub:'Di grid terbaik', cls:'yellow'},
    {val:d.rank1_faskes,                   lbl:'Faskes Rank 1',     sub:'Mall+RS+Sekolah+Pasar', cls:'blue'},
  ];
  document.getElementById('kpi-row').innerHTML = kpis.map(k=>`
    <div class="kpi ${k.cls}">
      <div class="kpi-val">${k.val}</div>
      <div class="kpi-lbl">${k.lbl}</div>
      <div class="kpi-sub">${k.sub}</div>
    </div>`).join('');

  // Chart distribusi grid
  const gridData = [
    {lbl:'Sangat Sesuai', val:d.grid_sangat_sesuai, total:d.total_grid, color:'#38a169'},
    {lbl:'Cukup Sesuai',  val:d.grid_cukup_sesuai,  total:d.total_grid, color:'#d69e2e'},
    {lbl:'Kurang Sesuai', val:d.grid_kurang_sesuai, total:d.total_grid, color:'#e53e3e'},
  ];
  const atmData = [
    {lbl:'Ideal',          val:d.atm_ideal,    total:d.total_atm, color:'#63b3ed'},
    {lbl:'Overload',       val:d.atm_overload, total:d.total_atm, color:'#fc8181'},
    {lbl:'Under-utilized', val:d.atm_underutil,total:d.total_atm, color:'#f6ad55'},
  ];
  document.getElementById('charts-row').innerHTML = `
    <div>
      <p style="font-size:13px;font-weight:600;margin-bottom:12px;color:#a0aec0">Kesesuaian Lokasi ATM Baru</p>
      ${gridData.map(r=>`
        <div class="chart-bar">
          <div class="bar-label">${r.lbl}</div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${r.val/r.total*100}%;background:${r.color}">
              ${r.val} grid
            </div>
          </div>
        </div>`).join('')}
    </div>
    <div>
      <p style="font-size:13px;font-weight:600;margin-bottom:12px;color:#a0aec0">Status ATM Existing</p>
      ${atmData.map(r=>`
        <div class="chart-bar">
          <div class="bar-label">${r.lbl}</div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${r.val/r.total*100}%;background:${r.color}">
              ${r.val} unit
            </div>
          </div>
        </div>`).join('')}
    </div>`;
});

// ── Grid table + map layers ──────────────────────────────────────────
fetch('/api/grid?top=30').then(r=>r.json()).then(data=>{
  // Map markers
  data.forEach(g=>{
    if(!g.centroid_lat) return;
    const col = COLOR[g.kategori] || '#718096';
    L.circleMarker([g.centroid_lat, g.centroid_lon],{
      radius:6, color:col, fillColor:col, fillOpacity:0.7, weight:1
    }).bindPopup(`
      <b>${g.grid_id}</b><br>
      Kategori: <b>${g.kategori}</b><br>
      Skor: <b>${g.skor.toFixed(4)}</b> · Rank #${g.rank}<br>
      Nasabah: ${g.jml_nasabah} · Faskes: ${g.jml_faskes}
    `).addTo(map);
  });

  // Table (top 15)
  const tbody = document.querySelector('#tbl-grid tbody');
  tbody.innerHTML = data.slice(0,15).map(g=>`
    <tr>
      <td>${g.rank}</td>
      <td style="font-family:monospace;font-size:11px">${g.grid_id}</td>
      <td><span class="badge-status badge-${g.kategori==='Sangat Sesuai'?'sangat':g.kategori==='Cukup Sesuai'?'cukup':'kurang'}">${g.kategori}</span></td>
      <td><b>${g.skor.toFixed(4)}</b></td>
      <td>${g.jml_nasabah}</td>
      <td>${g.jml_faskes}</td>
    </tr>`).join('');
});

// ── ATM table ────────────────────────────────────────────────────────
fetch('/api/atm').then(r=>r.json()).then(data=>{
  // Overload markers
  data.filter(a=>a.status==='Overload').forEach(a=>{
    L.circleMarker([a.lat,a.lon],{
      radius:5,color:'#fc8181',fillColor:'#fc8181',fillOpacity:.9,weight:1
    }).bindPopup(`<b>ATM ${a.bank}</b><br>Status: <b>Overload</b><br>Transaksi: ${a.total_transaksi}`).addTo(map);
  });

  const tbody = document.querySelector('#tbl-atm tbody');
  const sample = data.slice(0,15);
  tbody.innerHTML = sample.map(a=>`
    <tr>
      <td>${a.bank}</td>
      <td><span class="badge-status badge-${a.status==='Ideal'?'ideal':a.status==='Overload'?'overload':'under'}">${a.status}</span></td>
      <td>${a.total_transaksi.toLocaleString()}</td>
      <td>${(a.rasio_pakai*100).toFixed(1)}%</td>
    </tr>`).join('');
});

function switchTab(name){
  document.querySelectorAll('.tab').forEach((t,i)=>{
    const tabs=['grid','atm','api'];
    t.classList.toggle('active', tabs[i]===name);
  });
  document.querySelectorAll('.tab-content').forEach((c,i)=>{
    const tabs=['grid','atm','api'];
    c.classList.toggle('active', tabs[i]===name);
  });
}
</script>
</body>
</html>
"""


# ─── ROUTES ─────────────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    return DASHBOARD_HTML


@app.route("/api/summary")
def api_summary():
    result = get_result()
    return jsonify(result["summary"])


@app.route("/api/grid")
def api_grid():
    top = int(request.args.get("top", 20))
    result = get_result()
    df = get_top_grids(result, n=top)
    # round harga untuk JSON
    df["harga_tanah"] = df["harga_tanah"].round(0)
    return jsonify(df.to_dict(orient="records"))


@app.route("/api/atm")
def api_atm():
    result = get_result()
    return jsonify(result["df_atm"].to_dict(orient="records"))


@app.route("/api/atm/<status>")
def api_atm_by_status(status):
    status_map = {
        "overload":  "Overload",
        "ideal":     "Ideal",
        "underutil": "Under-utilized",
        "Overload":  "Overload",
        "Ideal":     "Ideal",
    }
    s = status_map.get(status, status)
    result = get_result()
    df = get_atm_by_status(result, status=s)
    return jsonify(df.to_dict(orient="records"))


@app.route("/api/heatmap-data")
def api_heatmap():
    """Sample nasabah untuk heatmap (max 500 titik)"""
    result = get_result()
    df = result["df_nasabah"].sample(min(500, len(result["df_nasabah"])), random_state=42)
    return jsonify(df[["lat", "lon"]].to_dict(orient="records"))


@app.route("/api/kecamatan-stats")
def api_kecamatan():
    result = get_result()
    df = result["df_atm"]
    stats = (
        df.groupby("kecamatan")
        .agg(
            total_atm=("atm_id", "count"),
            overload=("status", lambda x: (x == "Overload").sum()),
            ideal=("status", lambda x: (x == "Ideal").sum()),
            underutil=("status", lambda x: (x == "Under-utilized").sum()),
            avg_transaksi=("total_transaksi", "mean"),
        )
        .round(1)
        .reset_index()
    )
    return jsonify(stats.to_dict(orient="records"))


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    """Jalankan ulang analisis dengan bobot custom."""
    data = request.get_json() or {}
    weights = data.get("weights", DEFAULT_WEIGHTS)
    # Validasi total bobot
    total = sum(weights.values())
    if abs(total - 1.0) > 0.05:
        return jsonify({"error": f"Total bobot harus mendekati 1.0, diterima: {total:.3f}"}), 400

    result = run_analysis(weights=weights)
    return jsonify({
        "message": "Analisis selesai",
        "weights_used": weights,
        "summary": result["summary"],
    })


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "service": "ATM Spatial Analysis API"})


if __name__ == "__main__":
    print("🚀 Flask ATM Analysis API")
    print("   Dashboard : http://localhost:5000")
    print("   API Docs  : http://localhost:5000/api/summary")
    app.run(debug=True, host="0.0.0.0", port=5000)