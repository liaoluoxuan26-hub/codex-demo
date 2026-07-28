import json
import sqlite3
from pathlib import Path


class ReportStore:
    def __init__(self, path: str = "data/books.db") -> None:
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, query TEXT NOT NULL, report TEXT NOT NULL, created_at TEXT NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def save(self, query: dict, report: dict) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO reports(query, report, created_at) VALUES (?, ?, ?)",
                (json.dumps(query, ensure_ascii=False), json.dumps(report, ensure_ascii=False), report["created_at"]),
            )
            return int(cursor.lastrowid)

    def get(self, report_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute("SELECT report FROM reports WHERE id = ?", (report_id,)).fetchone()
        return json.loads(row[0]) if row else None

