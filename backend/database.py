"""SQLite time-series storage for plant sensor readings and alerts."""

import sqlite3
import logging
import threading
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

_CREATE_READINGS = """
CREATE TABLE IF NOT EXISTS sensor_readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT    NOT NULL,
    location    TEXT    NOT NULL,
    plant_name  TEXT    NOT NULL,
    moisture    REAL,
    temperature REAL,
    humidity    REAL,
    light       REAL,
    battery     REAL
);
CREATE INDEX IF NOT EXISTS idx_readings_plant_time
    ON sensor_readings(location, plant_name, timestamp);
"""

_CREATE_ALERTS = """
CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT    NOT NULL,
    location    TEXT    NOT NULL,
    plant_name  TEXT    NOT NULL,
    alert_type  TEXT    NOT NULL,
    severity    TEXT    NOT NULL,
    message     TEXT    NOT NULL,
    ai_response TEXT
);
"""

_CREATE_DEVICE_PROFILES = """
CREATE TABLE IF NOT EXISTS device_profiles (
    location    TEXT NOT NULL,
    plant_name  TEXT NOT NULL,
    profile_key TEXT NOT NULL,
    PRIMARY KEY (location, plant_name)
);
"""

_CREATE_DEVICE_INFO = """
CREATE TABLE IF NOT EXISTS device_info (
    location    TEXT NOT NULL,
    plant_name  TEXT NOT NULL,
    ip_address  TEXT,
    last_seen   TEXT,
    PRIMARY KEY (location, plant_name)
);
"""


class Database:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: paho-mqtt callbacks run on a background thread
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10.0)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._configure_sqlite()
        self._init_tables()
        logger.info("Database opened at %s", db_path)

    def _configure_sqlite(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=10000")
            self._conn.commit()

    def _init_tables(self) -> None:
        with self._lock:
            self._conn.executescript(
                _CREATE_READINGS + _CREATE_ALERTS + _CREATE_DEVICE_PROFILES + _CREATE_DEVICE_INFO
            )
            self._conn.commit()

    def _execute_write(self, query: str, params: tuple) -> None:
        attempts = 3
        for attempt in range(1, attempts + 1):
            try:
                with self._lock:
                    self._conn.execute(query, params)
                    self._conn.commit()
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == attempts:
                    raise
                logger.warning("Database is locked, retrying write (%d/%d)", attempt, attempts)
                time.sleep(0.05 * attempt)

    def _execute_fetchall(self, query: str, params: tuple) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return rows

    def _execute_fetchone(self, query: str, params: tuple) -> sqlite3.Row | None:
        with self._lock:
            row = self._conn.execute(query, params).fetchone()
        return row

    # ------------------------------------------------------------------
    # Readings
    # ------------------------------------------------------------------

    def store_reading(
        self,
        location: str,
        plant_name: str,
        moisture: float,
        temperature: float,
        humidity: float,
        light: float,
        battery: float,
    ) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        self._execute_write(
            """
            INSERT INTO sensor_readings
                (timestamp, location, plant_name, moisture, temperature, humidity, light, battery)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (ts, location, plant_name, moisture, temperature, humidity, light, battery),
        )

    def get_recent_readings(self, location: str, plant_name: str, hours: int = 24) -> list[dict]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        rows = self._execute_fetchall(
            """
            SELECT * FROM sensor_readings
            WHERE location = ? AND plant_name = ? AND timestamp >= ?
            ORDER BY timestamp ASC
            """,
            (location, plant_name, cutoff),
        )
        return [dict(r) for r in rows]

    def get_latest_reading(self, location: str, plant_name: str) -> dict | None:
        row = self._execute_fetchone(
            """
            SELECT * FROM sensor_readings
            WHERE location = ? AND plant_name = ?
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (location, plant_name),
        )
        return dict(row) if row else None

    def get_all_plants(self, since_hours: int | None = None) -> list[tuple[str, str]]:
        if since_hours is not None:
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=since_hours)).isoformat()
            rows = self._execute_fetchall(
                """
                SELECT DISTINCT location, plant_name FROM sensor_readings
                WHERE timestamp >= ?
                ORDER BY location, plant_name
                """,
                (cutoff,),
            )
        else:
            rows = self._execute_fetchall(
                "SELECT DISTINCT location, plant_name FROM sensor_readings ORDER BY location, plant_name",
                tuple(),
            )
        return [(r["location"], r["plant_name"]) for r in rows]

    def set_profile_assignment(self, location: str, plant_name: str, profile_key: str) -> None:
        self._execute_write(
            """
            INSERT INTO device_profiles (location, plant_name, profile_key)
            VALUES (?, ?, ?)
            ON CONFLICT(location, plant_name) DO UPDATE SET profile_key = excluded.profile_key
            """,
            (location, plant_name, profile_key),
        )

    def get_profile_assignment(self, location: str, plant_name: str) -> str | None:
        row = self._execute_fetchone(
            """
            SELECT profile_key FROM device_profiles
            WHERE location = ? AND plant_name = ?
            LIMIT 1
            """,
            (location, plant_name),
        )
        return row["profile_key"] if row else None

    # ------------------------------------------------------------------
    # Device info
    # ------------------------------------------------------------------

    def update_device_info(
        self, location: str, plant_name: str, ip_address: str | None = None
    ) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        self._execute_write(
            """
            INSERT INTO device_info (location, plant_name, ip_address, last_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(location, plant_name) DO UPDATE SET
                ip_address = COALESCE(excluded.ip_address, device_info.ip_address),
                last_seen  = excluded.last_seen
            """,
            (location, plant_name, ip_address, ts),
        )

    def get_device_info(self, location: str, plant_name: str) -> dict | None:
        row = self._execute_fetchone(
            "SELECT * FROM device_info WHERE location = ? AND plant_name = ?",
            (location, plant_name),
        )
        return dict(row) if row else None

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    def store_alert(
        self,
        location: str,
        plant_name: str,
        alert_type: str,
        severity: str,
        message: str,
        ai_response: str | None = None,
    ) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        self._execute_write(
            """
            INSERT INTO alerts
                (timestamp, location, plant_name, alert_type, severity, message, ai_response)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (ts, location, plant_name, alert_type, severity, message, ai_response),
        )

    def get_recent_alerts(self, hours: int = 24) -> list[dict]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        rows = self._execute_fetchall(
            "SELECT * FROM alerts WHERE timestamp >= ? ORDER BY timestamp DESC",
            (cutoff,),
        )
        return [dict(r) for r in rows]

    def get_recent_alerts_for_plant(
        self, location: str, plant_name: str, hours: int = 24
    ) -> list[dict]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        rows = self._execute_fetchall(
            """
            SELECT * FROM alerts
            WHERE location = ? AND plant_name = ? AND timestamp >= ?
            ORDER BY timestamp DESC
            """,
            (location, plant_name, cutoff),
        )
        return [dict(r) for r in rows]

    def get_last_alert_time(self, location: str, plant_name: str) -> str | None:
        """Return ISO timestamp of the most recent alert for this plant, or None."""
        row = self._execute_fetchone(
            """
            SELECT timestamp FROM alerts
            WHERE location = ? AND plant_name = ?
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (location, plant_name),
        )
        return row["timestamp"] if row else None

    # ------------------------------------------------------------------
    # Global queries
    # ------------------------------------------------------------------

    def get_global_latest_timestamp(self) -> str | None:
        row = self._execute_fetchone(
            "SELECT MAX(timestamp) AS ts FROM sensor_readings", tuple()
        )
        return row["ts"] if row else None

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------

    def clear_plant_data(self, location: str, plant_name: str) -> None:
        """Delete all readings, alerts, device info, and profile for a plant."""
        with self._lock:
            for table in ("sensor_readings", "alerts", "device_profiles", "device_info"):
                self._conn.execute(
                    f"DELETE FROM {table} WHERE location = ? AND plant_name = ?",
                    (location, plant_name),
                )
            self._conn.commit()
        logger.info("Cleared all data for %s/%s", location, plant_name)

    def close(self) -> None:
        self._conn.close()
        logger.info("Database connection closed")
