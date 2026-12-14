import json
import pandas as pd
from config import RAW_DIR, OUTPUT_DIRS, ensure_output_dirs
from database import connect

def main():
    ensure_output_dirs()
    source_files = sorted(RAW_DIR.glob("*_data.csv"))
    if not source_files:
        raise FileNotFoundError(RAW_DIR)

    # Ambil sampel dari file sumber pertama, lalu cocokkan dengan partition query.
    source = pd.read_csv(source_files[0], nrows=500)
    source["Time"] = pd.to_numeric(source["Time"], errors="coerce")
    source["Value"] = pd.to_numeric(source["Value"], errors="coerce")
    source = source.dropna(subset=["Time", "DeviceId", "Sensor", "Value"])

    cluster, session = connect()
    checked = []
    matched = 0
    missing = 0
    try:
        for row in source.head(30).itertuples(index=False):
            epoch = int(row.Time)
            device = str(row.DeviceId)
            sensor = str(row.Sensor)
            value = float(row.Value)
            ts = pd.to_datetime(epoch, unit="s", utc=True).tz_convert(None).to_pydatetime()
            day = ts.date()

            result = session.execute("""
                SELECT reading_time, value
                FROM history_by_device_day
                WHERE device_id=%s AND sensor=%s AND reading_date=%s
                  AND reading_time=%s
            """, (device, sensor, day, ts))
            found = list(result)
            # Beberapa baris sumber dapat berbagi timestamp. Nilai yang sama
            # harus ditemukan pada salah satu event di timestamp tersebut.
            is_match = any(float(item.value) == value for item in found)
            if is_match:
                matched += 1
            else:
                missing += 1
            checked.append({
                "source_file": source_files[0].name,
                "device_id": device, "sensor": sensor,
                "timestamp_utc": ts.isoformat(), "source_value": value,
                "matching_cassandra_event": is_match,
                "events_at_timestamp": len(found)
            })

        latest_rows = session.execute(
            "SELECT device_id, sensor, reading_time, value FROM latest_by_device"
        )
        latest = [{
            "device_id": r.device_id, "sensor": r.sensor,
            "reading_time_utc": r.reading_time.isoformat() if r.reading_time else None,
            "value": r.value
        } for r in latest_rows]
    finally:
        session.shutdown()
        cluster.shutdown()

    result = {
        "source_sample_file": source_files[0].name,
        "source_sample_rows_checked": len(checked),
        "matched_rows": matched,
        "unmatched_rows": missing,
        "sample_validation_passed": missing == 0,
        "latest_partition_count": len(latest),
        "latest_samples": latest[:20],
        "limitations": [
            "Pemeriksaan ini memvalidasi sampel sumber, bukan menghitung seluruh baris tabel Cassandra.",
            "Jangan memakai SELECT COUNT(*) global pada tabel besar sebagai validasi rutin.",
            "Jumlah baris sumber dan baris valid yang dikirim harus dibandingkan menggunakan dataset_inventory.json dan ingestion_run.json."
        ],
        "sample_details": checked
    }
    out = OUTPUT_DIRS["validation"] / "database_validation_overview.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "sample_details"}, indent=2))
    print(f"Hasil: {out}")

if __name__ == "__main__":
    main()
