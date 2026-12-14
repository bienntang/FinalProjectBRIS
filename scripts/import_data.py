import argparse
import json
import time
import uuid
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from itertools import islice

import numpy as np
import pandas as pd
from cassandra import OperationTimedOut, WriteTimeout
from cassandra.query import BatchStatement, BatchType, ConsistencyLevel
from tqdm import tqdm

from config import CHUNK_SIZE, KNOWN_SENSORS, OUTPUT_DIRS, RAW_DIR, ensure_output_dirs
from database import connect

SAFE_MAX_PENDING = 160
BATCH_SIZE = 32
DEVICES_SET = set("ABCDEFGH")
SENSORS_SET = set(KNOWN_SENSORS)


def get_files(max_files=None):
    files = sorted(RAW_DIR.glob("*_data.csv"))
    return files[:max_files] if max_files else files


def parse_file_worker(path):
    """Parsing CSV & grouping per partition key di thread terpisah (tanpa IPC pipe overhead)."""
    filename = path.name
    row_offset = 0
    total_rows = 0
    valid_rows = 0

    history_groups = defaultdict(list)
    metric_groups = defaultdict(list)
    local_latest = {}

    for chunk in pd.read_csv(
        path,
        usecols=["Time", "DeviceId", "Sensor", "Value"],
        chunksize=max(CHUNK_SIZE, 100000),
    ):
        total_rows += len(chunk)

        chunk["Time"] = pd.to_numeric(chunk["Time"], errors="coerce")
        chunk["Value"] = pd.to_numeric(chunk["Value"], errors="coerce")
        chunk = chunk.dropna(subset=["Time", "DeviceId", "Sensor", "Value"])

        chunk["DeviceId"] = chunk["DeviceId"].astype(str).str.strip()
        chunk["Sensor"] = chunk["Sensor"].astype(str).str.strip()

        mask = chunk["DeviceId"].isin(DEVICES_SET) & chunk["Sensor"].isin(SENSORS_SET)
        chunk = chunk[mask]
        if chunk.empty:
            continue

        epochs = chunk["Time"].astype(np.int64).tolist()
        dt_series = pd.to_datetime(chunk["Time"], unit="s", utc=True).dt.tz_localize(None)
        reading_times = dt_series.dt.to_pydatetime().tolist()
        reading_dates = dt_series.dt.date.tolist()

        dev_list = chunk["DeviceId"].tolist()
        sen_list = chunk["Sensor"].tolist()
        val_list = chunk["Value"].astype(float).tolist()

        ns = uuid.NAMESPACE_URL
        for i in range(len(epochs)):
            device = dev_list[i]
            sensor = sen_list[i]
            r_time = reading_times[i]
            r_date = reading_dates[i]
            val = val_list[i]
            ep = epochs[i]

            event_id = uuid.uuid5(
                ns, f"{filename}|{row_offset}|{ep}|{device}|{sensor}|{val}"
            )

            history_groups[(device, sensor, r_date)].append(
                (device, sensor, r_date, r_time, event_id, val, filename)
            )
            metric_groups[(sensor, r_date)].append(
                (sensor, r_date, r_time, device, event_id, val, filename)
            )

            key = (device, sensor)
            prev = local_latest.get(key)
            if prev is None or r_time > prev[0]:
                local_latest[key] = (r_time, r_date, val)

            valid_rows += 1
            row_offset += 1

    history_batches = []
    for rows in history_groups.values():
        for start_idx in range(0, len(rows), BATCH_SIZE):
            history_batches.append(rows[start_idx : start_idx + BATCH_SIZE])

    metric_batches = []
    for rows in metric_groups.values():
        for start_idx in range(0, len(rows), BATCH_SIZE):
            metric_batches.append(rows[start_idx : start_idx + BATCH_SIZE])

    return total_rows, valid_rows, history_batches, metric_batches, local_latest


def drain_oldest(session, pending, max_retries=3):
    future, stmt = pending.popleft()
    try:
        future.result()
    except (WriteTimeout, OperationTimedOut):
        for attempt in range(max_retries):
            time.sleep(0.5 * (attempt + 1))
            try:
                session.execute(stmt)
                return
            except (WriteTimeout, OperationTimedOut):
                if attempt == max_retries - 1:
                    raise


def enqueue_batch(session, pending, prepared_stmt, rows, max_pending):
    if len(rows) == 1:
        bound = prepared_stmt.bind(rows[0])
        future = session.execute_async(bound)
        pending.append((future, bound))
    else:
        batch = BatchStatement(
            batch_type=BatchType.UNLOGGED,
            consistency_level=ConsistencyLevel.ONE,
        )
        for r in rows:
            batch.add(prepared_stmt, r)
        future = session.execute_async(batch)
        pending.append((future, batch))

    while len(pending) >= max_pending:
        drain_oldest(session, pending)


def ingest_files(files, max_pending=SAFE_MAX_PENDING, progress=True):
    cluster, session = connect()
    session.default_timeout = 30.0

    insert_history = session.prepare("""
        INSERT INTO history_by_device_day
        (device_id, sensor, reading_date, reading_time, event_id, value, source_file)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """)
    insert_history.consistency_level = ConsistencyLevel.ONE

    insert_metric = session.prepare("""
        INSERT INTO measurements_by_metric_day
        (sensor, reading_date, reading_time, device_id, event_id, value, source_file)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """)
    insert_metric.consistency_level = ConsistencyLevel.ONE

    insert_latest = session.prepare("""
        INSERT INTO latest_by_device
        (device_id, sensor, reading_time, reading_date, value)
        VALUES (?, ?, ?, ?, ?)
    """)
    insert_latest.consistency_level = ConsistencyLevel.ONE

    select_latest = session.prepare("""
        SELECT reading_time, value FROM latest_by_device
        WHERE device_id = ? AND sensor = ?
    """)

    latest_cache = {}
    for device in DEVICES_SET:
        for sensor in SENSORS_SET:
            row = session.execute(select_latest, (device, sensor)).one()
            if row:
                latest_cache[(device, sensor)] = [
                    row.reading_time,
                    row.reading_time.date(),
                    row.value,
                    False,
                ]
            else:
                latest_cache[(device, sensor)] = [None, None, None, False]

    pending = deque()
    total_rows = 0
    valid_rows = 0
    start = time.perf_counter()

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            file_iter = iter(files)
            pbar = tqdm(total=len(files), desc="Ingest file") if progress else None
            try:
                while True:
                    # Batasi maksimal 8 file di memori agar RAM tidak membengkak
                    batch_files = list(islice(file_iter, 8))
                    if not batch_files:
                        break

                    for f_total, f_valid, h_batches, m_batches, local_latest in pool.map(
                        parse_file_worker, batch_files
                    ):
                        total_rows += f_total
                        valid_rows += f_valid
                        for b in h_batches:
                            enqueue_batch(session, pending, insert_history, b, max_pending)
                        for b in m_batches:
                            enqueue_batch(session, pending, insert_metric, b, max_pending)
                        for key, (r_time, r_date, val) in local_latest.items():
                            cached = latest_cache[key]
                            if cached[0] is None or r_time > cached[0]:
                                cached[0], cached[1], cached[2], cached[3] = (
                                    r_time,
                                    r_date,
                                    val,
                                    True,
                                )

                        if pbar:
                            pbar.update(1)
            finally:
                if pbar:
                    pbar.close()

        while pending:
            drain_oldest(session, pending)

        latest_updates = 0
        for (device, sensor), (r_time, r_date, val, is_updated) in latest_cache.items():
            if is_updated and r_time is not None:
                session.execute(insert_latest, (device, sensor, r_time, r_date, val))
                latest_updates += 1

    finally:
        session.shutdown()
        cluster.shutdown()

    elapsed = time.perf_counter() - start
    return {
        "files": len(files),
        "rows_processed": total_rows,
        "valid_rows": valid_rows,
        "latest_updates": latest_updates,
        "elapsed_seconds": round(elapsed, 3),
        "rows_per_second": round(valid_rows / elapsed, 2) if elapsed else 0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-files", type=int, default=None)
    parser.add_argument("--part", type=str, default=None, help="Format: 1/2, 2/2, dst.")
    args = parser.parse_args()

    ensure_output_dirs()
    files = get_files(args.max_files)

    if args.part:
        idx, total = map(int, args.part.split("/"))
        files = files[idx - 1 :: total]
        part_tag = args.part.replace("/", "_of_")
        out = OUTPUT_DIRS["validation"] / f"ingestion_run_{part_tag}.json"
    else:
        out = OUTPUT_DIRS["validation"] / "ingestion_run.json"

    print(f"File yang diproses: {len(files)}")
    result = ingest_files(files)

    if args.part:
        result["scope"] = f"part {args.part} of sorted CSV files"
    elif args.max_files is not None:
        result["scope"] = f"first {args.max_files} sorted CSV files"
    else:
        result["scope"] = "all sorted CSV files"

    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result)
    print(f"Hasil: {out}")


if __name__ == "__main__":
    main()