import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import config

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

_BJT = timezone(timedelta(hours=8))


def _get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(config.DATABASE_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
    return _conn


def init_db() -> None:
    with _lock:
        conn = _get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gpu_locks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                host TEXT NOT NULL,
                gpu_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                locked_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                UNIQUE(host, gpu_id)
            )
        """)
        conn.commit()
        _cleanup_expired_unlocked()


def _cleanup_expired_unlocked() -> None:
    _get_conn().execute(
        "DELETE FROM gpu_locks WHERE expires_at < ?",
        (_utcnow(),),
    )
    _get_conn().commit()


def _cleanup_expired() -> None:
    with _lock:
        _cleanup_expired_unlocked()


def _utcnow() -> str:
    return datetime.now(_BJT).strftime("%Y-%m-%d %H:%M:%S")


def lock_gpu(
    host: str,
    gpu_id: int,
    user_id: str,
    user_name: str,
    duration_minutes: int,
) -> dict:
    with _lock:
        _cleanup_expired_unlocked()
        conn = _get_conn()
        now = datetime.now(_BJT)
        locked_at = now.strftime("%Y-%m-%d %H:%M:%S")
        expires_at = (now + timedelta(minutes=duration_minutes)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        try:
            conn.execute(
                "INSERT INTO gpu_locks (host, gpu_id, user_id, user_name, locked_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (host, gpu_id, user_id, user_name, locked_at, expires_at),
            )
            conn.commit()
            return {"success": True, "locked_at": locked_at, "expires_at": expires_at}
        except sqlite3.IntegrityError:
            row = conn.execute(
                "SELECT user_id, user_name, expires_at FROM gpu_locks WHERE host = ? AND gpu_id = ?",
                (host, gpu_id),
            ).fetchone()
            if row:
                return {
                    "success": False,
                    "conflict": {
                        "user_id": row["user_id"],
                        "user_name": row["user_name"],
                        "expires_at": row["expires_at"],
                    },
                }
            return {"success": False, "error": "未知冲突"}


def unlock_gpu(host: str, gpu_id: int, user_id: str) -> dict:
    with _lock:
        _cleanup_expired_unlocked()
        conn = _get_conn()
        row = conn.execute(
            "SELECT user_id, user_name FROM gpu_locks WHERE host = ? AND gpu_id = ?",
            (host, gpu_id),
        ).fetchone()
        if not row:
            return {"success": False, "error": "该 GPU 未被锁定"}
        conn.execute(
            "DELETE FROM gpu_locks WHERE host = ? AND gpu_id = ?",
            (host, gpu_id),
        )
        conn.commit()
        return {
            "success": True,
            "previous_owner": row["user_name"],
            "previous_owner_id": row["user_id"],
        }


def get_host_status(host: str) -> list[dict]:
    with _lock:
        _cleanup_expired_unlocked()
        conn = _get_conn()
        rows = conn.execute(
            "SELECT gpu_id, user_id, user_name, locked_at, expires_at "
            "FROM gpu_locks WHERE host = ?",
            (host,),
        ).fetchall()
        return [dict(r) for r in rows]
