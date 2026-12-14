from cassandra.cluster import Cluster
from cassandra.policies import DCAwareRoundRobinPolicy
from config import CASSANDRA_HOST, CASSANDRA_PORT, LOCAL_DC, KEYSPACE

def connect(keyspace=None):
    cluster = Cluster(
        [CASSANDRA_HOST],
        port=CASSANDRA_PORT,
        load_balancing_policy=DCAwareRoundRobinPolicy(local_dc=LOCAL_DC),
    )
    session = cluster.connect(keyspace or KEYSPACE)
    return cluster, session

def connect_without_keyspace():
    cluster = Cluster(
        [CASSANDRA_HOST],
        port=CASSANDRA_PORT,
        load_balancing_policy=DCAwareRoundRobinPolicy(local_dc=LOCAL_DC),
    )
    return cluster, cluster.connect()
