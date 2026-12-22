"""SQLite run storage. Each run is immutable and identified by an ID."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

def connect():
    path=Path(os.environ.get("AGENTPROOF_DB","data/agentproof.sqlite3"))
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path,timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created REAL NOT NULL, payload TEXT NOT NULL)")
    return conn

def save(run):
    with closing(connect()) as conn, conn:
        conn.execute("INSERT INTO runs VALUES (?,?,?)",(run["id"],run["created_at"],json.dumps(run)))
    return run

def get(run_id):
    with closing(connect()) as conn:
        row=conn.execute("SELECT payload FROM runs WHERE id=?",(run_id,)).fetchone()
    return json.loads(row[0]) if row else None

def listing(limit=30):
    with closing(connect()) as conn:
        rows=conn.execute("SELECT payload FROM runs ORDER BY created DESC LIMIT ?",(limit,)).fetchall()
    return [{k:v for k,v in json.loads(row[0]).items() if k!="results"} for row in rows]
