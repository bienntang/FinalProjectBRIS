USE bristol_smart_building;

-- One row per device/sensor combination, updated only when a newer source
-- timestamp is encountered by the importer.
CREATE TABLE IF NOT EXISTS latest_by_device (
    device_id text,
    sensor text,
    reading_time timestamp,
    reading_date date,
    value double,
    PRIMARY KEY ((device_id, sensor))
);

-- Bounded daily partitions. event_id preserves distinct source rows that
-- share the same device, sensor and timestamp.
CREATE TABLE IF NOT EXISTS history_by_device_day (
    device_id text,
    sensor text,
    reading_date date,
    reading_time timestamp,
    event_id uuid,
    value double,
    source_file text,
    PRIMARY KEY ((device_id, sensor, reading_date), reading_time, event_id)
) WITH CLUSTERING ORDER BY (reading_time DESC, event_id ASC);

-- Query-oriented table for a sensor type on a given day across devices.
CREATE TABLE IF NOT EXISTS measurements_by_metric_day (
    sensor text,
    reading_date date,
    reading_time timestamp,
    device_id text,
    event_id uuid,
    value double,
    source_file text,
    PRIMARY KEY ((sensor, reading_date), reading_time, device_id, event_id)
) WITH CLUSTERING ORDER BY (reading_time DESC, device_id ASC, event_id ASC);
