import argparse
import json
from config import OUTPUT_DIRS, ensure_output_dirs
from import_data import get_files, ingest_files

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--file-counts", default="1,5,10,25",
                   help="Jumlah file CSV untuk subset benchmark")
    args = p.parse_args()
    ensure_output_dirs()
    counts = [int(x.strip()) for x in args.file_counts.split(",") if x.strip()]
    all_files = get_files()
    records = []
    for n in counts:
        chosen = all_files[:min(n, len(all_files))]
        result = ingest_files(chosen, progress=False)
        result["requested_file_count"] = n
        records.append(result)
        print(result)
    out = OUTPUT_DIRS["benchmarks"] / "ingestion_benchmark.json"
    out.write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"Hasil: {out}")

if __name__ == "__main__":
    main()
