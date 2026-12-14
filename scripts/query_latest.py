import argparse
import json
from config import OUTPUT_DIRS, ensure_output_dirs
from database import connect

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", required=True)
    parser.add_argument("--sensor", required=True)
    args = parser.parse_args()
    ensure_output_dirs()
    cluster, session = connect()
    try:
        row = session.execute("""
            SELECT device_id, sensor, reading_time, reading_date, value
            FROM latest_by_device WHERE device_id=%s AND sensor=%s
        """, (args.device, args.sensor)).one()
        if row is None:
            print("Data tidak ditemukan.")
            return
        result = {
            "device_id": row.device_id, "sensor": row.sensor,
            "reading_time_utc": row.reading_time.isoformat(),
            "reading_date": str(row.reading_date), "value": row.value
        }
        out = OUTPUT_DIRS["query_results"] / "latest_result.json"
        out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
    finally:
        session.shutdown()
        cluster.shutdown()

if __name__ == "__main__":
    main()
