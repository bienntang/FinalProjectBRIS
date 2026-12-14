import json
import pandas as pd
import matplotlib.pyplot as plt
from config import OUTPUT_DIRS, ensure_output_dirs

def main():
    ensure_output_dirs()
    bench_dir = OUTPUT_DIRS["benchmarks"]
    ingest_path = bench_dir / "ingestion_benchmark.json"
    query_path = bench_dir / "query_benchmark.json"
    if ingest_path.exists():
        ingest = pd.DataFrame(json.loads(ingest_path.read_text(encoding="utf-8")))
        ingest.to_csv(bench_dir / "ingestion_benchmark.csv", index=False)
        if not ingest.empty:
            plt.figure()
            plt.plot(ingest["valid_rows"], ingest["rows_per_second"], marker="o")
            plt.xlabel("Jumlah baris sumber yang diproses")
            plt.ylabel("Throughput (rows/second)")
            plt.title("Ingestion Throughput")
            plt.tight_layout()
            plt.savefig(OUTPUT_DIRS["figures"] / "ingestion_throughput.png", dpi=160)
            plt.close()
    if query_path.exists():
        query = pd.DataFrame(json.loads(query_path.read_text(encoding="utf-8")))
        query.to_csv(bench_dir / "query_benchmark.csv", index=False)
        if not query.empty:
            plt.figure()
            plt.bar(query["query"], query["mean_latency_ms"])
            plt.xlabel("Jenis query")
            plt.ylabel("Rata-rata latency (ms)")
            plt.title("Query Latency")
            plt.tight_layout()
            plt.savefig(OUTPUT_DIRS["figures"] / "query_latency.png", dpi=160)
            plt.close()
    print("Analisis benchmark selesai. Periksa outputs/benchmarks dan outputs/figures.")

if __name__ == "__main__":
    main()
