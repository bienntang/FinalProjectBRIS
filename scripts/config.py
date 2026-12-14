from pathlib import Path
import os
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DATASET_ROOT = (
    PROJECT_ROOT / "data" / "raw" / "fwlmb11wni392kodtyljkw4n2"
)
RAW_DIR = DATASET_ROOT / "files_csv"

OUTPUT_ROOT = PROJECT_ROOT / "outputs"
OUTPUT_DIRS = {
    "inventory": OUTPUT_ROOT / "inventory",
    "validation": OUTPUT_ROOT / "validation",
    "query_results": OUTPUT_ROOT / "query_results",
    "daily_summary": OUTPUT_ROOT / "daily_summary",
    "benchmarks": OUTPUT_ROOT / "benchmarks",
    "analysis": OUTPUT_ROOT / "analysis",
    "figures": OUTPUT_ROOT / "figures",
}

CASSANDRA_HOST = os.getenv("CASSANDRA_HOST", "127.0.0.1")
CASSANDRA_PORT = int(os.getenv("CASSANDRA_PORT", "9042"))
KEYSPACE = os.getenv("CASSANDRA_KEYSPACE", "bristol_smart_building")
LOCAL_DC = os.getenv("CASSANDRA_LOCAL_DC", "datacenter1")
CHUNK_SIZE = int(os.getenv("CSV_CHUNK_SIZE", "50000"))
MAX_PENDING_WRITES = int(os.getenv("MAX_PENDING_WRITES", "2000"))

EXPECTED_COLUMNS = ["Time", "DeviceId", "Sensor", "Value"]
KNOWN_SENSORS = [
    "Temperature", "Humidity", "Pressure", "Gas",
    "Accelerometer", "Light", "MIC", "RSSI"
]

def ensure_output_dirs():
    for path in OUTPUT_DIRS.values():
        path.mkdir(parents=True, exist_ok=True)
