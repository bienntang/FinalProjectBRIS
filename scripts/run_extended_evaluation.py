"""
Evaluasi lanjutan untuk melengkapi seluruh skenario pengujian yang diminta pada
panduan proyek akhir:
1. Validasi sampel lintas periode (awal, tengah, akhir dataset)
2. Pengujian rentang waktu pendek, 1 hari penuh, dan multi-hari (7 hari)
3. Pengujian perangkat dengan data jarang / berhenti lebih awal (Device H)
4. Pemeriksaan timestamp duplikat & fungsi event_id
5. Pengujian batas pergantian hari (UTC midnight boundary)
6. Pembacaan kualitas pengukuran (MIC) dan RSSI
7. Investigasi anomali sensor IR pada file sumber CSV
8. Eksperimen desain retensi (TTL) pada tabel uji terisolasi
"""
import json
import statistics
import time
from collections import Counter
from datetime import date, datetime, timedelta

import pandas as pd

from config import OUTPUT_DIRS, RAW_DIR, ensure_output_dirs
from database import connect


def timed_query(session, query, params=()):
    t0 = time.perf_counter()
    rows = list(session.execute(query, params))
    return rows, round((time.perf_counter() - t0) * 1000, 3)


def validate_cross_period_samples(session, source_files):
    indices = [0, len(source_files) // 2, len(source_files) - 1]
    labels = ["awal", "tengah", "akhir"]
    summary = []
    total_checked = 0
    total_matched = 0

    for label, idx in zip(labels, indices):
        path = source_files[idx]
        df = pd.read_csv(path, nrows=200)
        df["Time"] = pd.to_numeric(df["Time"], errors="coerce")
        df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
        df = df.dropna(subset=["Time", "DeviceId", "Sensor", "Value"])
        df = df[df["Sensor"] != "IR"].head(30)

        matched = 0
        for row in df.itertuples(index=False):
            ts = pd.to_datetime(int(row.Time), unit="s", utc=True).tz_localize(None).to_pydatetime()
            day = ts.date()
            found = list(session.execute(
                """
                SELECT value FROM history_by_device_day
                WHERE device_id=%s AND sensor=%s AND reading_date=%s AND reading_time=%s
                """,
                (str(row.DeviceId), str(row.Sensor), day, ts),
            ))
            if any(abs(float(r.value) - float(row.Value)) < 1e-6 for r in found):
                matched += 1

        checked = len(df)
        total_checked += checked
        total_matched += matched
        summary.append({
            "period": label,
            "file": path.name,
            "rows_checked": checked,
            "matched_rows": matched,
            "passed": matched == checked,
        })

    return {
        "total_checked": total_checked,
        "total_matched": total_matched,
        "all_passed": total_checked == total_matched,
        "periods": summary,
    }


def investigate_ir_sensor(source_files):
    """Cari kemunculan sensor IR pada beberapa file sampel untuk dokumentasi anomali."""
    ir_files_found = 0
    devices_with_ir = Counter()
    sample_records = []
    first_ir_file = None
    last_ir_file = None

    for path in source_files:
        # Cepat: cek string ',IR,' di teks file sebelum parse CSV penuh
        text = path.read_text(encoding="utf-8", errors="ignore")
        if ",IR," not in text:
            continue
        ir_files_found += 1
        if first_ir_file is None:
            first_ir_file = path.name
        last_ir_file = path.name

        for line in text.splitlines()[1:]:
            if ",IR," in line:
                parts = line.split(",")
                if len(parts) == 4 and parts[2] == "IR":
                    devices_with_ir[parts[1]] += 1
                    if len(sample_records) < 5:
                        ts = datetime.utcfromtimestamp(int(parts[0])).isoformat() + "Z"
                        sample_records.append({
                            "file": path.name,
                            "time_utc": ts,
                            "device_id": parts[1],
                            "sensor": parts[2],
                            "value": float(parts[3]),
                        })

    return {
        "files_containing_ir": ir_files_found,
        "total_ir_rows_counted": sum(devices_with_ir.values()),
        "first_file": first_ir_file,
        "last_file": last_ir_file,
        "devices_with_ir": dict(sorted(devices_with_ir.items())),
        "samples": sample_records,
    }


def test_extended_scenarios(session):
    results = {}

    # 1. Rentang waktu pendek vs 1 hari penuh vs 7 hari (Device D, Temperature)
    rows_100, ms_100 = timed_query(
        session,
        """SELECT reading_time, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s LIMIT 100""",
        ("D", "Temperature", date(2022, 2, 12)),
    )
    rows_day, ms_day = timed_query(
        session,
        """SELECT reading_time, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
        ("D", "Temperature", date(2022, 2, 12)),
    )

    t0 = time.perf_counter()
    rows_7d = 0
    for offset in range(7):
        d = date(2022, 2, 11) + timedelta(days=offset)
        r = list(session.execute(
            """SELECT reading_time, value FROM history_by_device_day
               WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
            ("D", "Temperature", d),
        ))
        rows_7d += len(r)
    ms_7d = round((time.perf_counter() - t0) * 1000, 3)

    results["time_range_comparison"] = {
        "short_100_rows": {"rows": len(rows_100), "latency_ms": ms_100},
        "full_single_day_2022_02_12": {"rows": len(rows_day), "latency_ms": ms_day},
        "multi_day_7d_2022_02_11_to_17": {"rows": rows_7d, "latency_ms": ms_7d},
    }

    # 2. Perangkat dengan data jarang / berhenti lebih awal (Device H)
    h_latest_rows, h_latest_ms = timed_query(
        session,
        "SELECT device_id, sensor, reading_time, value FROM latest_by_device WHERE device_id=%s AND sensor=%s",
        ("H", "Temperature"),
    )
    h_last_day_rows, h_last_day_ms = timed_query(
        session,
        """SELECT reading_time, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
        ("H", "Temperature", date(2022, 7, 20)),
    )
    h_after_stop_rows, h_after_stop_ms = timed_query(
        session,
        """SELECT reading_time, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
        ("H", "Temperature", date(2022, 7, 24)),
    )
    results["sparse_or_early_stopped_device_H"] = {
        "latest_timestamp_utc": h_latest_rows[0].reading_time.isoformat() if h_latest_rows else None,
        "latest_value": h_latest_rows[0].value if h_latest_rows else None,
        "latest_latency_ms": h_latest_ms,
        "rows_on_last_active_day_2022_07_20": len(h_last_day_rows),
        "latency_ms_last_active_day": h_last_day_ms,
        "rows_on_final_dataset_day_2022_07_24": len(h_after_stop_rows),
        "latency_ms_empty_partition": h_after_stop_ms,
    }

    # 3. Pemeriksaan timestamp duplikat pada 1 hari penuh (Device D, Temperature, 2022-02-12)
    ts_counts = Counter(r.reading_time for r in rows_day)
    dup_timestamps = {ts.isoformat(): cnt for ts, cnt in ts_counts.items() if cnt > 1}
    # Cek juga pada hari lain (2022-02-15, hari pergantian pola file)
    rows_day2, _ = timed_query(
        session,
        """SELECT reading_time, event_id, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
        ("D", "Temperature", date(2022, 2, 15)),
    )
    ts_counts2 = Counter(r.reading_time for r in rows_day2)
    dup_timestamps2 = {ts.isoformat(): cnt for ts, cnt in ts_counts2.items() if cnt > 1}
    results["duplicate_timestamp_check"] = {
        "day_2022_02_12_total_rows": len(rows_day),
        "day_2022_02_12_unique_timestamps": len(ts_counts),
        "day_2022_02_12_duplicate_timestamps_count": len(dup_timestamps),
        "day_2022_02_15_total_rows": len(rows_day2),
        "day_2022_02_15_unique_timestamps": len(ts_counts2),
        "day_2022_02_15_duplicate_timestamps_count": len(dup_timestamps2),
        "sample_duplicates": list(dup_timestamps.items())[:5] or list(dup_timestamps2.items())[:5],
    }

    # 4. Pengujian batas pergantian hari (UTC midnight boundary: 2022-02-11 23:55 -> 2022-02-12 00:05)
    before_mid, ms_before = timed_query(
        session,
        """SELECT reading_time, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s
             AND reading_time >= %s""",
        ("D", "Temperature", date(2022, 2, 11), datetime(2022, 2, 11, 23, 55, 0)),
    )
    after_mid, ms_after = timed_query(
        session,
        """SELECT reading_time, value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s
             AND reading_time <= %s""",
        ("D", "Temperature", date(2022, 2, 12), datetime(2022, 2, 12, 0, 5, 0)),
    )
    results["utc_midnight_boundary"] = {
        "2022_02_11_23_55_to_23_59_rows": len(before_mid),
        "last_before_midnight": before_mid[0].reading_time.isoformat() if before_mid else None,
        "latency_ms_before": ms_before,
        "2022_02_12_00_00_to_00_05_rows": len(after_mid),
        "first_after_midnight": after_mid[-1].reading_time.isoformat() if after_mid else None,
        "latency_ms_after": ms_after,
    }

    # 5. Kualitas pengukuran (MIC) dan sinyal (RSSI) - Fitur minimum #6
    mic_rows, mic_ms = timed_query(
        session,
        """SELECT value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
        ("D", "MIC", date(2022, 2, 12)),
    )
    rssi_rows, rssi_ms = timed_query(
        session,
        """SELECT value FROM history_by_device_day
           WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
        ("D", "RSSI", date(2022, 2, 12)),
    )
    mic_vals = [float(r.value) for r in mic_rows]
    rssi_vals = [float(r.value) for r in rssi_rows]
    results["quality_and_signal_metrics"] = {
        "device": "D",
        "date": "2022-02-12",
        "MIC": {
            "count": len(mic_vals),
            "latency_ms": mic_ms,
            "value_distribution": dict(sorted(Counter(mic_vals).items())),
        },
        "RSSI": {
            "count": len(rssi_vals),
            "latency_ms": rssi_ms,
            "mean": round(statistics.mean(rssi_vals), 3) if rssi_vals else None,
            "min": min(rssi_vals) if rssi_vals else None,
            "max": max(rssi_vals) if rssi_vals else None,
        },
    }

    return results


def run_ttl_design_experiment(session):
    """Eksperimen desain TTL (retensi) terisolasi - bukan atribut dataset asli."""
    session.execute("""
        CREATE TABLE IF NOT EXISTS ttl_design_experiment (
            device_id text,
            sensor text,
            reading_time timestamp,
            value double,
            PRIMARY KEY ((device_id, sensor), reading_time)
        )
    """)
    ts = datetime(2022, 2, 11, 13, 45, 53)
    session.execute(
        """
        INSERT INTO ttl_design_experiment (device_id, sensor, reading_time, value)
        VALUES (%s, %s, %s, %s) USING TTL 5
        """,
        ("D", "Temperature", ts, 22.55500030517578),
    )
    before = list(session.execute(
        """
        SELECT value, TTL(value) AS remaining_ttl
        FROM ttl_design_experiment
        WHERE device_id=%s AND sensor=%s AND reading_time=%s
        """,
        ("D", "Temperature", ts),
    ))
    time.sleep(6)
    after = list(session.execute(
        """
        SELECT value, TTL(value) AS remaining_ttl
        FROM ttl_design_experiment
        WHERE device_id=%s AND sensor=%s AND reading_time=%s
        """,
        ("D", "Temperature", ts),
    ))
    session.execute("DROP TABLE IF EXISTS ttl_design_experiment")

    return {
        "note": "Eksperimen desain retensi pada tabel uji terisolasi (bukan atribut dataset asli).",
        "ttl_seconds": 5,
        "rows_immediately_after_insert": len(before),
        "remaining_ttl_immediately": before[0].remaining_ttl if before else None,
        "rows_after_6_seconds": len(after),
        "expired_as_expected": len(before) == 1 and len(after) == 0,
    }


def main():
    ensure_output_dirs()
    source_files = sorted(RAW_DIR.glob("*_data.csv"))
    cluster, session = connect()
    try:
        print("1. Validasi lintas periode (awal, tengah, akhir)...")
        cross_val = validate_cross_period_samples(session, source_files)
        print("2. Pengujian skenario lanjutan (rentang waktu, device H, duplikat, batas hari, MIC/RSSI)...")
        scenarios = test_extended_scenarios(session)
        print("3. Eksperimen desain TTL (retensi 5 detik)...")
        ttl_exp = run_ttl_design_experiment(session)
    finally:
        session.shutdown()
        cluster.shutdown()

    print("4. Investigasi anomali sensor IR pada 3.319 file CSV...")
    ir_info = investigate_ir_sensor(source_files)

    output = {
        "cross_period_validation": cross_val,
        "extended_scenarios": scenarios,
        "ttl_design_experiment": ttl_exp,
        "ir_sensor_anomaly": ir_info,
    }
    out_path = OUTPUT_DIRS["validation"] / "extended_evaluation.json"
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
    print(f"Disimpan ke: {out_path}")


if __name__ == "__main__":
    main()
