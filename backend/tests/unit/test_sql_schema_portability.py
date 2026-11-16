"""DDL is portable across the two SQL engines, even without a live PG server."""
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.schema import CreateTable

from app.storage.sql.models import metadata


def test_schema_compiles_for_sqlite_and_postgresql():
    assert len(metadata.tables) == 18
    for dialect in (sqlite.dialect(), postgresql.dialect()):
        ddl = [str(CreateTable(table).compile(dialect=dialect)) for table in metadata.sorted_tables]
        assert len(ddl) == 18
        assert all("CREATE TABLE" in statement for statement in ddl)
