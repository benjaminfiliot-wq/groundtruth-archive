"""Connexion transactionnelle et sélection du stockage relationnel."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

Database = Path | str
DATABASE_ERRORS = (sqlite3.Error, psycopg.Error)


def database_path(root: Path | None = None) -> Database:
    if url := os.getenv("GROUNDTRUTH_DATABASE_URL"):
        if not url.startswith(("postgresql://", "postgres://")):
            raise ValueError("GROUNDTRUTH_DATABASE_URL doit être une URL Postgres")
        return url
    root = root or Path.cwd()
    if root.name == "backend" and not (root / "packs").exists():
        root = root.parent
    return Path(os.getenv("GROUNDTRUTH_DB", root / "data" / "groundtruth.db"))


class PostgresConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, parameters=()):
        return self.connection.execute(query.replace("?", "%s"), parameters)


@contextmanager
def connect(database: Database):
    if isinstance(database, str):
        with psycopg.connect(database, row_factory=dict_row, connect_timeout=3) as connection:
            yield PostgresConnection(connection)
        return
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
    finally:
        connection.close()


@contextmanager
def schema_connection(database: Database):
    with connect(database) as connection:
        if isinstance(database, str):
            connection.execute("SELECT pg_advisory_xact_lock(678942531)")
        else:
            connection.execute("BEGIN IMMEDIATE")
        yield connection
