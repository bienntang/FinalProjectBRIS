# FinalProjectBRIS

Implementasi wide-column database menggunakan **Apache Cassandra 4.1** (Docker) dan **Python** untuk menyimpan dan menganalisis data telemetri sensor IoT gedung pintar.

## Dataset

Seluruh data diambil dari dataset publik **Multi-sensor, Multi-device Smart Building Indoor Environmental Dataset** (University of Bristol, proyek SYNERGIA):

- Repositori: https://data.bris.ac.uk/data/dataset/fwlmb11wni392kodtyljkw4n2
- DOI Dataset: https://doi.org/10.5523/bris.fwlmb11wni392kodtyljkw4n2
- Artikel: https://doi.org/10.1016/j.dib.2023.109392
- Lisensi: Non-Commercial Government Licence for public sector information (v2)
- Sitasi: Ufuk Erol, Francesco Raimondo, James Pope, Sam Gunner, George Oikonomou (2023): *Multi-sensor, Multi-device Smart Building Indoor Environmental Dataset*. https://doi.org/10.5523/bris.fwlmb11wni392kodtyljkw4n2

Cakupan berkas yang dipakai: **3.319 file CSV** (`2,2 GiB`, total `75.800.480` baris, rentang UTC `2022-02-11` s.d. `2022-07-24`) dengan 4 kolom (`Time, DeviceId, Sensor, Value`) dari 8 perangkat (`A`–`H`). Proses ingest memuat 8 kanal sensor utama (`Temperature`, `Humidity`, `Pressure`, `Gas`, `Accelerometer`, `Light`, `MIC`, `RSSI`) sebanyak `75.482.404` baris dengan nilai asli tanpa konversi satuan. Selisih `318.076` baris berasal dari label `IR` yang muncul khusus pada perangkat `H` (24 Mei–20 Juli 2022).

## Model Tabel Cassandra

Keyspace: `bristol_smart_building` (`SimpleStrategy`, `replication_factor = 1`).

1. **`latest_by_device`** — `PRIMARY KEY ((device_id, sensor))`
   Menyimpan pembacaan terakhir untuk setiap pasangan perangkat dan sensor (`64` partisi).
2. **`history_by_device_day`** — `PRIMARY KEY ((device_id, sensor, reading_date), reading_time, event_id)` dengan `CLUSTERING ORDER BY (reading_time DESC, event_id ASC)`
   Menyimpan riwayat per perangkat, sensor, dan hari UTC. Dipakai untuk kueri riwayat pendek/panjang, ringkasan harian, serta pengecekan `MIC` dan `RSSI`.
3. **`measurements_by_metric_day`** — `PRIMARY KEY ((sensor, reading_date), reading_time, device_id, event_id)` dengan `CLUSTERING ORDER BY (reading_time DESC, device_id ASC, event_id ASC)`
   Menyimpan pengukuran per jenis sensor dan hari UTC lintas perangkat (`A`–`H`).

Pembagian partisi berdasarkan `reading_date` menjaga ukuran partisi tetap kecil, sedangkan `event_id` (UUIDv5 deterministik) menjaga keunikan baris pada detik yang sama sekaligus membuat proses impor bersifat idempoten. Seluruh kueri utama berjalan tanpa `ALLOW FILTERING`.

## Struktur Proyek

```text
FinalProjectBRIS/
├── cassandra/
│   ├── docker-compose.yml
│   └── cql/
│       ├── create_keyspace.cql
│       ├── create_tables.cql
│       └── validation_queries.cql
├── scripts/
│   ├── config.py
│   ├── database.py
│   ├── inspect_dataset.py
│   ├── prepare_dataset.py
│   ├── create_schema.py
│   ├── import_data.py
│   ├── validate_data.py
│   ├── query_latest.py
│   ├── query_history.py
│   ├── query_by_sensor.py
│   ├── generate_daily_summary.py
│   ├── test_query_scenarios.py
│   ├── run_extended_evaluation.py
│   ├── benchmark_ingestion.py
│   ├── benchmark_queries.py
│   └── analyze_performance.py
├── outputs/.gitkeep
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Cara Menjalankan

1. **Siapkan dataset & environment**
   Unduh arsip dataset dari repositori University of Bristol lalu ekstrak folder CSV ke `data/raw/fwlmb11wni392kodtyljkw4n2/files_csv/`.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   Copy-Item .env.example .env
   ```

2. **Jalankan Cassandra (Docker)**

   ```powershell
   docker compose -f cassandra/docker-compose.yml up -d
   docker exec -it cassandra-bristol nodetool status
   ```

   Tunggu sampai status node menunjukkan `UN`.

3. **Inventarisasi data & buat skema**

   ```powershell
   .\.venv\Scripts\python.exe scripts/inspect_dataset.py
   .\.venv\Scripts\python.exe scripts/prepare_dataset.py
   .\.venv\Scripts\python.exe scripts/create_schema.py
   ```

4. **Impor data & validasi**

   ```powershell
   # Uji 1 berkas terlebih dahulu
   .\.venv\Scripts\python.exe scripts/import_data.py --max-files 1
   .\.venv\Scripts\python.exe scripts/validate_data.py

   # Benchmark subset, lalu impor seluruh 3.319 berkas
   .\.venv\Scripts\python.exe scripts/benchmark_ingestion.py --file-counts 1,5,10,25
   .\.venv\Scripts\python.exe scripts/import_data.py
   .\.venv\Scripts\python.exe scripts/validate_data.py
   ```

5. **Jalankan kueri, ringkasan harian, evaluasi, & benchmark**

   ```powershell
   .\.venv\Scripts\python.exe scripts/query_latest.py --device D --sensor Temperature
   .\.venv\Scripts\python.exe scripts/query_history.py --device D --sensor Temperature --date 2022-02-11 --limit 100
   .\.venv\Scripts\python.exe scripts/query_by_sensor.py --sensor Temperature --date 2022-02-11
   .\.venv\Scripts\python.exe scripts/generate_daily_summary.py --device D --sensor Temperature --start-date 2022-02-11 --end-date 2022-02-14

   .\.venv\Scripts\python.exe scripts/test_query_scenarios.py --device D --sensor Temperature --date 2022-02-11
   .\.venv\Scripts\python.exe scripts/run_extended_evaluation.py
   .\.venv\Scripts\python.exe scripts/benchmark_queries.py --device D --sensor Temperature --date 2022-02-11 --repeats 20
   .\.venv\Scripts\python.exe scripts/analyze_performance.py
   ```

## Ringkasan Hasil Pengujian

- **Full ingestion:** `75.482.404` baris masuk dalam `3.891,75` detik (`19.395,51 rows/s`), `0` dropped mutations.
- **Validasi:** `30/30` sampel awal dan `90/90` sampel lintas periode awal–tengah–akhir cocok 100%.
- **Latency baca (20x repeat):** `latest` `14,70 ms`, `history_100` `12,06 ms`, `sensor_100` `15,53 ms`.
- **Ukuran partisi (`nodetool tablestats`):** total beban disk `3,99 GiB`; `history_by_device_day` rata-rata `591 KiB` (maks `2,24 MiB`), `measurements_by_metric_day` rata-rata `4,72 MiB` (maks `6,68 MiB`).
- **Retensi (TTL):** diuji terpisah pada tabel uji sementara (`USING TTL 5`, terhapus otomatis setelah 6 detik) sebagai eksperimen desain, tidak diterapkan pada data historis utama.
- **Keterbatasan:** agregasi harian dihitung di sisi aplikasi Python, dan pengujian dilakukan pada konfigurasi single-node (`RF = 1`).
