"""SQLite database for deployment history and state persistence."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class DeploymentDB:
    """SQLite-backed storage for deployment records and audit log."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def __enter__(self) -> DeploymentDB:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _init_schema(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS deployments (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                version TEXT NOT NULL,
                environment TEXT NOT NULL,
                strategy TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                services_json TEXT NOT NULL DEFAULT '[]',
                started_at TEXT,
                completed_at TEXT,
                error TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS deployment_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deployment_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                service TEXT,
                message TEXT NOT NULL,
                metadata_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (deployment_id) REFERENCES deployments(id)
            );

            CREATE INDEX IF NOT EXISTS idx_deployments_env
                ON deployments(environment);
            CREATE INDEX IF NOT EXISTS idx_deployments_status
                ON deployments(status);
            CREATE INDEX IF NOT EXISTS idx_events_deployment
                ON deployment_events(deployment_id);
        """)
        self.conn.commit()

    def create_deployment(
        self,
        deployment_id: str,
        name: str,
        version: str,
        environment: str,
        strategy: str,
        services: list[str],
    ) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            """INSERT INTO deployments
               (id, name, version, environment, strategy, status, services_json, started_at)
               VALUES (?, ?, ?, ?, ?, 'deploying', ?, ?)""",
            (deployment_id, name, version, environment, strategy, json.dumps(services), now),
        )
        self.conn.commit()
        return self.get_deployment(deployment_id)

    def update_deployment_status(
        self,
        deployment_id: str,
        status: str,
        error: str | None = None,
    ) -> None:
        params: list[Any] = [status]
        sql = "UPDATE deployments SET status = ?"
        if status in ("healthy", "failed", "rolled_back"):
            sql += ", completed_at = ?"
            params.append(datetime.now(UTC).isoformat())
        if error:
            sql += ", error = ?"
            params.append(error)
        sql += " WHERE id = ?"
        params.append(deployment_id)
        self.conn.execute(sql, params)
        self.conn.commit()

    def get_deployment(self, deployment_id: str) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT * FROM deployments WHERE id = ?", (deployment_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Deployment {deployment_id} not found")
        return self._row_to_dict(row)

    def list_deployments(
        self,
        environment: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if environment:
            rows = self.conn.execute(
                "SELECT * FROM deployments WHERE environment = ? ORDER BY created_at DESC LIMIT ?",
                (environment, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM deployments ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def add_event(
        self,
        deployment_id: str,
        event_type: str,
        message: str,
        service: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.conn.execute(
            """INSERT INTO deployment_events
               (deployment_id, event_type, service, message, metadata_json)
               VALUES (?, ?, ?, ?, ?)""",
            (deployment_id, event_type, service, message, json.dumps(metadata or {})),
        )
        self.conn.commit()

    def get_events(self, deployment_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM deployment_events WHERE deployment_id = ? ORDER BY created_at",
            (deployment_id,),
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_last_successful(self, environment: str, name: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            """SELECT * FROM deployments
               WHERE environment = ? AND name = ? AND status = 'healthy'
               ORDER BY completed_at DESC LIMIT 1""",
            (environment, name),
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        if "services_json" in d:
            d["services"] = json.loads(d.pop("services_json"))
        if "metadata_json" in d:
            d["metadata"] = json.loads(d.pop("metadata_json"))
        return d

    def close(self) -> None:
        self.conn.close()
