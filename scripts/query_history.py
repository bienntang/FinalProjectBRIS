import argparse
import pandas as pd
from config import OUTPUT_DIRS, ensure_output_dirs
from database import connect

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", required=True)
    parser.add_argument("--sensor", required=True)
    parser.add_argument("--date", required=True, help="YYYY-MM-DD, UTC")
    parser.add_argument("--limit", type=int, default=1000)
    args = parser.parse_args()
    ensure_output_dirs()
    cluster, session = connect()
    try:
        rows = session.execute("""
            SELECT reading_time, event_id, value, source_file
            FROM history_by_device_day
            WHERE device_id=%s AND sensor=%s AND reading_date=%s
            LIMIT %s
        """, (args.device, args.sensor, pd.Timestamp(args.date).date(), args.limit))
        data = [{
            "reading_time_utc": r.reading_time.isoformat(),
            "event_id": str(r.event_id), "value": r.value,
            "source_file": r.source_file
        } for r in rows]
        out = OUTPUT_DIRS["query_results"] / "history_result.csv"
        pd.DataFrame(data).to_csv(out, index=False)
        print(f"Baris dikembalikan: {len(data)}")
        print(f"Hasil: {out}")
    finally:
        session.shutdown()
        cluster.shutdown()

if __name__ == "__main__":
    main()
