USE bristol_smart_building;

-- Replace values with a real device/sensor/date found in inventory.
SELECT * FROM latest_by_device
WHERE device_id = 'D' AND sensor = 'Temperature';

SELECT * FROM history_by_device_day
WHERE device_id = 'D'
  AND sensor = 'Temperature'
  AND reading_date = '2022-02-11'
LIMIT 20;

SELECT * FROM measurements_by_metric_day
WHERE sensor = 'Temperature'
  AND reading_date = '2022-02-11'
LIMIT 20;
