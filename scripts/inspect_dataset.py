import json
from collections import Counter
from pathlib import Path
import pandas as pd
from tqdm import tqdm
from config import RAW_DIR, CHUNK_SIZE, OUTPUT_DIRS, ensure_output_dirs, EXPECTED_COLUMNS

def main():
    ensure_output_dirs()
    csv_files = sorted(RAW_DIR.glob("*_data.csv"))
    if not csv_files:
        raise FileNotFoundError(f"Tidak ada *_data.csv di {RAW_DIR}")

    device_counts = Counter()
    sensor_counts = Counter()
    file_rows = []
    total_rows = 0
    invalid_timestamp = 0
    invalid_value = 0
    missing_by_column = Counter()
    min_epoch, max_epoch = None, None

    for path in tqdm(csv_files, desc="Memeriksa CSV"):
        rows_this_file = 0
        for chunk in pd.read_csv(path, chunksize=CHUNK_SIZE):
            missing_cols = set(EXPECTED_COLUMNS) - set(chunk.columns)
            if missing_cols:
                raise ValueError(f"Kolom hilang pada {path.name}: {sorted(missing_cols)}")
            total_rows += len(chunk)
            rows_this_file += len(chunk)
            for col in EXPECTED_COLUMNS:
                missing_by_column[col] += int(chunk[col].isna().sum())
            device_counts.update(chunk["DeviceId"].dropna().astype(str))
            sensor_counts.update(chunk["Sensor"].dropna().astype(str))
            epoch = pd.to_numeric(chunk["Time"], errors="coerce")
            vals = pd.to_numeric(chunk["Value"], errors="coerce")
            invalid_timestamp += int(epoch.isna().sum())
            invalid_value += int(vals.isna().sum())
            if epoch.notna().any():
                lo, hi = int(epoch.min()), int(epoch.max())
                min_epoch = lo if min_epoch is None else min(min_epoch, lo)
                max_epoch = hi if max_epoch is None else max(max_epoch, hi)
        file_rows.append({"file": path.name, "size_bytes": path.stat().st_size,
                          "rows": rows_this_file})

    summary = {
        "dataset_directory": str(RAW_DIR),
        "csv_file_count": len(csv_files),
        "total_rows": total_rows,
        "devices": dict(sorted(device_counts.items())),
        "sensors": dict(sorted(sensor_counts.items())),
        "missing_values_by_column": dict(missing_by_column),
        "invalid_timestamp_values": invalid_timestamp,
        "invalid_measurement_values": invalid_value,
        "min_epoch_utc": min_epoch,
        "max_epoch_utc": max_epoch,
        "min_datetime_utc": pd.to_datetime(min_epoch, unit="s", utc=True).isoformat() if min_epoch else None,
        "max_datetime_utc": pd.to_datetime(max_epoch, unit="s", utc=True).isoformat() if max_epoch else None,
        "timestamp_interpretation": "Unix Epoch seconds; UTC as documented in README",
    }
    out = OUTPUT_DIRS["inventory"]
    (out / "dataset_inventory.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    pd.DataFrame(file_rows).to_csv(out / "file_manifest.csv", index=False)
    pd.DataFrame([{"device_id": k, "rows": v} for k, v in sorted(device_counts.items())]).to_csv(
        out / "device_counts.csv", index=False)
    pd.DataFrame([{"sensor": k, "rows": v} for k, v in sorted(sensor_counts.items())]).to_csv(
        out / "sensor_counts.csv", index=False)
    print(json.dumps(summary, indent=2))
    print(f"\nHasil disimpan di: {out}")

if __name__ == "__main__":
    main()
