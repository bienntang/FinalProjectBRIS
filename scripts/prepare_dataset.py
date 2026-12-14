"""
Tahap persiapan tanpa menggandakan dataset 2.2 GiB.
Memeriksa header, tipe data, nilai kosong, dan menyimpan manifest.
Data mentah tetap tidak diubah; import_data.py membaca CSV sumber secara streaming.
"""
import json
import pandas as pd
from config import RAW_DIR, CHUNK_SIZE, OUTPUT_DIRS, EXPECTED_COLUMNS, ensure_output_dirs

def main():
    ensure_output_dirs()
    paths = sorted(RAW_DIR.glob("*_data.csv"))
    if not paths:
        raise FileNotFoundError(RAW_DIR)
    checks = []
    for path in paths:
        header = pd.read_csv(path, nrows=0).columns.tolist()
        if header != EXPECTED_COLUMNS:
            raise ValueError(f"Header {path.name} tidak sesuai: {header}")
        row_count = 0
        bad_time = bad_value = 0
        for chunk in pd.read_csv(path, chunksize=CHUNK_SIZE):
            row_count += len(chunk)
            bad_time += int(pd.to_numeric(chunk["Time"], errors="coerce").isna().sum())
            bad_value += int(pd.to_numeric(chunk["Value"], errors="coerce").isna().sum())
        checks.append({
            "file": path.name, "rows": row_count,
            "invalid_time": bad_time, "invalid_value": bad_value,
            "header_valid": True
        })
    out = OUTPUT_DIRS["inventory"] / "preparation_check.json"
    out.write_text(json.dumps({
        "files_checked": len(checks),
        "all_headers_valid": all(x["header_valid"] for x in checks),
        "files": checks
    }, indent=2), encoding="utf-8")
    print(f"Pemeriksaan selesai. Manifest: {out}")

if __name__ == "__main__":
    main()
