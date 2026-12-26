import os, sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
  pw TEXT, balance INTEGER NOT NULL CHECK(balance>=0), is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS txns(id INTEGER PRIMARY KEY, sender INTEGER, receiver INTEGER,
  amount INTEGER, created REAL, score REAL, flagged INTEGER);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT,
  at TEXT DEFAULT CURRENT_TIMESTAMP);
"""

@contextmanager
def connect():
    con = sqlite3.connect(os.getenv("DB_PATH", "bank.db"), timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:  # commit on success, roll back on error
            yield con
    finally:
        con.close()

def init():
    with connect() as con:
        con.executescript(SCHEMA)
