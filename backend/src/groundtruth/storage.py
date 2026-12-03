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


@contextmanager
def scheduler_lock(database: Database):
    """Un seul ordonnanceur par base, avec libération automatique si le processus s'arrête."""
    if isinstance(database, str):
        with psycopg.connect(database, autocommit=True, connect_timeout=3) as connection:
            acquired, = connection.execute(
                "SELECT pg_try_advisory_lock(678942532, hashtext(current_schema()))"
            ).fetchone()
            if not acquired:
                raise RuntimeError("Un ordonnanceur Groundtruth utilise déjà cette base")
            yield
        return
    lock_path = database.resolve().with_suffix(database.suffix + ".scheduler.db")
    connection = sqlite3.connect(lock_path, timeout=0)
    try:
        try:
            connection.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("Verrou de l'ordonnanceur Groundtruth indisponible") from exc
        yield
    finally:
        connection.close()
