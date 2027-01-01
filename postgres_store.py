"""PostgreSQL backend for the same local inventory workflows."""
from contextlib import closing
from pathlib import Path
import re
from queue import Empty, Full, LifoQueue
from time import monotonic

import psycopg2
from psycopg2.extras import DictCursor


class Cursor(DictCursor):
    @property
    def lastrowid(self):
        return self.fetchone()[0]


# Only dashboard reads share idle connections. Never share a transaction.
_idle = LifoQueue(maxsize=2)


class Store:
    def __init__(self, url, *, dashboard=False):
        self.reusable = dashboard
        self.url = url
        if dashboard:
            try:
                dsn, stamp, conn = _idle.get_nowait()
            except Empty:
                pass
            else:
                if dsn == url and monotonic() - stamp < 45 and not conn.closed:
                    self.db = conn
                    try:
                        # The first transaction setup also detects dropped sockets.
                        self.ensure_transaction()
                        return
                    except (psycopg2.OperationalError, psycopg2.InterfaceError):
                        pass
                conn.close()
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
        if re.match(r'\s*insert into (?!attempts\b|requests\b|order_terms\b|print_settings\b)', sql, re.I):
            sql += " RETURNING id"
        if isinstance(args,dict):
            sql = re.sub(r"(?<!:):([a-z]+)",r"%(\1)s",sql)
        cur.execute(sql.replace('?', '%s'), args)
        return cur

    def page(self, queries):
        """Fetch trusted, parameterized dashboard reads in one snapshot."""
        parts, params = [], []
        for sql, args in queries.values():
            parts.append("(select json_agg(r) from (" + sql + ") as r)")
            params.extend(args)
        result = self.execute("select " + ", ".join(parts), tuple(params)).fetchone()
        return {name: result[i] or [] for i, name in enumerate(queries)}

    def executemany(self, sql, args):
        self.ensure_transaction()
        with self.db.cursor() as cur:
            cur.executemany(sql.replace('?', '%s'), args)

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def close(self):
        if self.reusable and not self.db.closed:
            self.reusable = False
            try:
                self.db.rollback()
                _idle.put_nowait((self.url, monotonic(), self.db))
                self.db = None
                return
            except (psycopg2.Error, Full):
                pass
        if self.db is not None:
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
