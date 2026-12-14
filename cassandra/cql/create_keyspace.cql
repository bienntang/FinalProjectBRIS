CREATE KEYSPACE IF NOT EXISTS bristol_smart_building
WITH replication = {
    'class': 'SimpleStrategy',
    'replication_factor': 1
};
