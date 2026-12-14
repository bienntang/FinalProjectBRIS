import argparse
import json
import statistics
import time
import pandas as pd
from config import OUTPUT_DIRS, ensure_output_dirs
from database import connect

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--device", required=True)
    p.add_argument("--sensor", required=True)
    p.add_argument("--date", required=True)
    p.add_argument("--repeats", type=int, default=20)
    args = p.parse_args()
    ensure_output_dirs()
    day = pd.Timestamp(args.date).date()
    cluster, session = connect()
    query_specs = {
        "latest": ("""SELECT * FROM latest_by_device
                      WHERE device_id=%s AND sensor=%s""",
                   (args.device, args.sensor)),
        "history_100": ("""SELECT * FROM history_by_device_day
                           WHERE device_id=%s AND sensor=%s AND reading_date=%s
                           LIMIT 100""", (args.device, args.sensor, day)),
        "sensor_100": ("""SELECT * FROM measurements_by_metric_day
                          WHERE sensor=%s AND reading_date=%s LIMIT 100""",
                       (args.sensor, day)),
    }
    results = []
    try:
        for name, (query, params) in query_specs.items():
            # Warm-up
            list(session.execute(query, params))
            timings = []
            row_count = 0
            for _ in range(args.repeats):
                t0 = time.perf_counter()
                rows = list(session.execute(query, params))
                timings.append((time.perf_counter() - t0) * 1000)
                row_count = len(rows)
            results.append({
                "query": name, "repeats": args.repeats,
                "rows_returned": row_count,
                "mean_latency_ms": statistics.mean(timings),
                "median_latency_ms": statistics.median(timings),
                "min_latency_ms": min(timings),
                "max_latency_ms": max(timings)
            })
    finally:
        session.shutdown()
        cluster.shutdown()
    out = OUTPUT_DIRS["benchmarks"] / "query_benchmark.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    main()
