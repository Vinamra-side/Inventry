"""PostgreSQL backend for the same local inventory workflows."""
from contextlib import closing
from pathlib import Path
import re

import psycopg2
from psycopg2.extras import DictCursor


class Cursor(DictCursor):
    @property
    def lastrowid(self):
        return self.fetchone()[0]


class Store:
    def __init__(self, url):
        self.db = psycopg2.connect(url, cursor_factory=Cursor, connect_timeout=8)

    def ensure_transaction(self):
        if self.db.get_transaction_status() != psycopg2.extensions.TRANSACTION_STATUS_IDLE:
            return
        with self.db.cursor() as c:
            # Transaction-local for compatibility with transaction pooling.
            c.execute(
                "SET LOCAL search_path TO saiko_v1; "
                "SET LOCAL TIME ZONE 'UTC'; "
                "SET LOCAL lock_timeout = '8s'"
            )

    def execute(self, sql, args=()):
        self.ensure_transaction()
        cur = self.db.cursor()
        if sql == 'begin immediate':
            # Match SQLite's single writer invariant, including reservations.
            cur.execute("SELECT pg_advisory_xact_lock(742109501)")
            return cur
        if re.match(r'\s*insert into (?!attempts\b|requests\b)', sql, re.I):
            sql += " RETURNING id"
        cur.execute(sql.replace('?', '%s'), args)
        return cur

    def executemany(self, sql, args):
        self.ensure_transaction()
        with self.db.cursor() as cur:
            cur.executemany(sql.replace('?', '%s'), args)

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, kind, value, tb):
        if kind:
            self.rollback()
        else:
            self.commit()


def initialize(url):
    schema = Path(__file__).with_name('schema.postgres.sql').read_text()
    with closing(Store(url)) as db, db:
        db.execute('begin immediate')
        with db.db.cursor() as cur:
            cur.execute(schema)
