"""Postgres: the permanent record of every endpoint and event."""

from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from courier.config import settings


def connect() -> psycopg.Connection:
    """Open a connection. Used as `with connect() as conn:`, it commits at the end."""
    return psycopg.connect(settings.database_url, row_factory=dict_row)


def create_tables() -> None:
    schema = (Path(__file__).parent / "schema.sql").read_text()
    with connect() as conn:
        # The lock stops the API and worker creating the tables at the same moment.
        conn.execute("SELECT pg_advisory_xact_lock(4201)")
        conn.execute(schema)
