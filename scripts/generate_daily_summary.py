import argparse
import pandas as pd
from config import OUTPUT_DIRS, ensure_output_dirs
from database import connect

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", required=True)
    parser.add_argument("--sensor", required=True)
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    args = parser.parse_args()
    ensure_output_dirs()
    start = pd.Timestamp(args.start_date).date()
    end = pd.Timestamp(args.end_date).date()
    if end < start:
        raise ValueError("end-date harus >= start-date")
    cluster, session = connect()
    summaries = []
    try:
        day = start
        while day <= end:
            rows = session.execute("""
                SELECT value FROM history_by_device_day
                WHERE device_id=%s AND sensor=%s AND reading_date=%s
            """, (args.device, args.sensor, day))
            values = [r.value for r in rows]
            if values:
                s = pd.Series(values, dtype="float64")
                summaries.append({
                    "device_id": args.device, "sensor": args.sensor,
                    "reading_date": str(day), "count": int(s.count()),
                    "mean": float(s.mean()), "min": float(s.min()),
                    "max": float(s.max()), "std": float(s.std())
                })
            day += pd.Timedelta(days=1)
    finally:
        session.shutdown()
        cluster.shutdown()
    out = OUTPUT_DIRS["daily_summary"] / f"daily_{args.device}_{args.sensor}.csv"
    pd.DataFrame(summaries).to_csv(out, index=False)
    print(pd.DataFrame(summaries).to_string(index=False))
    print(f"Hasil: {out}")

if __name__ == "__main__":
    main()
