# Enterprise NOC Web Dashboard & Automated Incident Logging

Aplikasi web **Network Operations Center (NOC)** berbasis **Python (Flask)**, **SQLite**, dan **Chart.js** untuk memantau kesehatan perangkat jaringan, keamanan fisik, dan sistem kelistrikan ruang server secara terpusat lengkap dengan pencatatan insiden otomatis (*Automated Incident Logging*) serta ekspor laporan CSV.

## Arsitektur Sistem

```mermaid
flowchart TD
    A[devices.json\nAsset Inventory] --> B[Flask REST API\napp.py]
    B --> C[(SQLite Database\nnoc_monitoring.db)]
    B --> D[Web NOC Dashboard\nTailwind CSS + Chart.js]
    C --> E[Automated Incident Logger\n& CSV Audit Export]
```

## Fitur Utama
- **Real-Time & Simulated Telemetry:** Mendukung mode `Scan Normal`, `Simulate Outage` (simulasi *failover* ISP2 Remala & penurunan baterai UPS Eaton), serta `Live TCP Check`.
- **Dual-WAN Latency Analytics:** Grafik perbandingan latensi secara historis antara **ISP1 Indosat** dan **ISP2 Remala**.
- **Automated Incident Database:** Setiap status `DOWN` atau baterai UPS di bawah ambang batas otomatis dicatat ke dalam database SQLite lengkap dengan tingkat keparahan (`CRITICAL` / `WARNING`).
- **Audit Report Export:** Fitur unduh riwayat insiden langsung ke format `.csv` untuk kebutuhan pelaporan operasional IT.

## Cara Menjalankan di Lokal

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Jalankan server web NOC:**
   ```bash
   python app.py
   ```

3. **Buka Dashboard di Browser:**
   Akses **`http://127.0.0.1:5000`** pada browser Anda.

   ## Tampilan Web NOC Dashboard
![NOC Dashboard Preview](noc-preview.png)