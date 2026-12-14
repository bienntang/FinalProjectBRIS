"""
Uji kasus representatif. Gunakan nilai device/sensor/tanggal yang benar
dari outputs/inventory setelah inspect_dataset.py selesai.
"""
import argparse
import time
import json
import pandas as pd
from config import OUTPUT_DIRS, ensure_output_dirs
from database import connect

def timed(session, query, params):
    t0 = time.perf_counter()
    rows = list(session.execute(query, params))
    return rows, (time.perf_counter() - t0) * 1000

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--device", required=True)
    p.add_argument("--sensor", required=True)
    p.add_argument("--date", required=True)
    args = p.parse_args()
    ensure_output_dirs()
    day = pd.Timestamp(args.date).date()
    cluster, session = connect()
    results = []
    try:
        cases = [
            ("latest", "SELECT * FROM latest_by_device WHERE device_id=%s AND sensor=%s",
             (args.device, args.sensor)),
            ("short_history", """SELECT * FROM history_by_device_day
             WHERE device_id=%s AND sensor=%s AND reading_date=%s LIMIT 100""",
             (args.device, args.sensor, day)),
            ("long_history_day_partition", """SELECT * FROM history_by_device_day
             WHERE device_id=%s AND sensor=%s AND reading_date=%s""",
             (args.device, args.sensor, day)),
            ("sensor_day", """SELECT * FROM measurements_by_metric_day
             WHERE sensor=%s AND reading_date=%s LIMIT 100""",
             (args.sensor, day)),
        ]
        for name, query, params in cases:
            rows, ms = timed(session, query, params)
            results.append({"scenario": name, "rows_returned": len(rows),
                            "latency_ms": round(ms, 3), "status": "success"})
    finally:
        session.shutdown()
        cluster.shutdown()
    out = OUTPUT_DIRS["validation"] / "query_scenarios.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    main()
