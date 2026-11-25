"""Local SQLite or hosted PostgreSQL, with the existing application row interface."""
import os
import re
import sqlite3

class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)

def row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(zip(names, values))

class Result:
    def __init__(self, cursor, lastrowid=None):
        self.cursor = cursor
        self.lastrowid = lastrowid
    def fetchone(self):
        return self.cursor.fetchone()
    def fetchall(self):
        return self.cursor.fetchall()
    def __iter__(self):
        return iter(self.cursor)
    @property
    def rowcount(self):
        return self.cursor.rowcount

class Postgres:
    def __init__(self, url):
        import psycopg
        self.con = psycopg.connect(url, row_factory=row_factory, connect_timeout=15)
    def execute(self, sql, args=()):
        sql = sql.replace('%', '%%').replace('?', '%s') if args else sql
        # Existing application uses lastrowid for these three inserts only.
        returning = bool(re.match(r'\s*INSERT INTO (users|workout_sessions|foods)\s*\(', sql, re.I))
        if returning:
            sql += ' RETURNING id'
        cur = self.con.execute(sql, args or None)
        return Result(cur, cur.fetchone()[0] if returning else None)
    def executemany(self, sql, rows):
        with self.con.cursor() as cur:
            cur.executemany(sql.replace('%', '%%').replace('?', '%s'), rows)
    def executescript(self, sql):
        self.con.execute(sql, prepare=False)
    def commit(self):
        self.con.commit()
    def close(self):
        self.con.close()

def connect_db(path):
    url = os.environ.get('DATABASE_URL')
    if url:
        return Postgres(url)
    con = sqlite3.connect(path, timeout=15)
    con.row_factory = sqlite3.Row
    return con
