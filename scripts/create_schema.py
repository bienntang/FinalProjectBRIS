from pathlib import Path
from database import connect_without_keyspace
from config import PROJECT_ROOT

def execute_cql_file(session, path):
    content = path.read_text(encoding="utf-8")
    statements = []
    for raw in content.split(";"):
        statement = "\n".join(line for line in raw.splitlines()
                              if not line.strip().startswith("--")).strip()
        if statement:
            statements.append(statement)
    for statement in statements:
        session.execute(statement)
        print("OK:", statement.splitlines()[0][:100])

def main():
    cql_dir = PROJECT_ROOT / "cassandra" / "cql"
    cluster, session = connect_without_keyspace()
    try:
        execute_cql_file(session, cql_dir / "create_keyspace.cql")
        execute_cql_file(session, cql_dir / "create_tables.cql")
    finally:
        session.shutdown()
        cluster.shutdown()
    print("Keyspace dan tabel berhasil dibuat.")

if __name__ == "__main__":
    main()
