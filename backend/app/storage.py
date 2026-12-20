"""Async SQLite persistence for ATHAR AI investigations, snapshots, verification logs, and eval runs."""

from __future__ import annotations

import json
from pathlib import Path

import aiosqlite

from app.config import Settings, get_settings
from app.schemas import (
    EvalReport,
    InvestigationResult,
    InvestigationSummary,
    WatchNotificationRecord,
    WatchRecord,
)


class InvestigationStorage:
    """SQLite storage layer for investigations, archive metadata, verification logs, and evals."""

    def __init__(self, db_path: Path | None = None, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self.db_path = db_path or cfg.db_path

    async def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_text TEXT NOT NULL,
                    input_type TEXT NOT NULL,
                    input_language TEXT NOT NULL,
                    snapshot_count INTEGER NOT NULL,
                    verified_change_count INTEGER NOT NULL,
                    title_preview TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS verification_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    investigation_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    snapshot_a_id TEXT NOT NULL,
                    snapshot_b_id TEXT NOT NULL,
                    dropped_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS eval_runs (
                    eval_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    total_cases INTEGER NOT NULL,
                    quote_accuracy REAL NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS watches (
                    watch_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    canonical_url TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    status TEXT NOT NULL,
                    next_check_at TEXT,
                    unwatch_token TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_watches_user_status ON watches (user_id, status)"
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_watches_due ON watches (status, next_check_at)"
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS watch_versions (
                    version_id TEXT PRIMARY KEY,
                    watch_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    investigation_id TEXT,
                    text_hash TEXT NOT NULL,
                    raw_hash TEXT NOT NULL,
                    http_status INTEGER NOT NULL,
                    captured_at TEXT NOT NULL,
                    archive_url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    noise_categories_json TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS watch_notifications (
                    notification_id TEXT PRIMARY KEY,
                    watch_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            await db.commit()

    async def save_investigation(self, result: InvestigationResult) -> None:
        await self.initialize()
        title_preview = ""
        if result.snapshots:
            title_preview = result.snapshots[0].title or result.normalized_input.atomic_claim
        else:
            title_preview = result.normalized_input.atomic_claim
        title_preview = (title_preview or result.input_text)[:140]

        payload = result.model_dump_json()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO investigations (
                    investigation_id, created_at, status, input_text, input_type,
                    input_language, snapshot_count, verified_change_count, title_preview, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.investigation_id,
                    result.created_at,
                    result.status,
                    result.input_text,
                    result.input_type,
                    result.normalized_input.input_language,
                    len(result.snapshots),
                    len(result.verified_changes),
                    title_preview,
                    payload,
                ),
            )
            await db.execute(
                "DELETE FROM verification_logs WHERE investigation_id = ?",
                (result.investigation_id,),
            )
            for fail in result.diagnostics.dropped_failures:
                await db.execute(
                    """
                    INSERT INTO verification_logs (
                        investigation_id, candidate_id, reason, snapshot_a_id, snapshot_b_id, dropped_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        result.investigation_id,
                        fail.candidate_id,
                        fail.reason,
                        fail.snapshot_a_id,
                        fail.snapshot_b_id,
                        fail.dropped_at,
                    ),
                )
            await db.commit()

    async def list_investigations(self, limit: int = 25) -> list[InvestigationSummary]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT investigation_id, created_at, status, input_text, input_type,
                       input_language, snapshot_count, verified_change_count, title_preview, payload_json
                FROM investigations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = await cursor.fetchall()
            summaries: list[InvestigationSummary] = []
            for r in rows:
                source_type = "news_article"
                official_label = ""
                num_hl_count = 0
                try:
                    raw_payload = json.loads(r["payload_json"])
                    if isinstance(raw_payload, dict):
                        st = raw_payload.get("source_type")
                        if st in {"news_article", "official_statistics_page"}:
                            source_type = st
                        off = raw_payload.get("official_source")
                        if isinstance(off, dict):
                            official_label = str(off.get("label") or off.get("authority") or "")
                        nh = raw_payload.get("numeric_highlights")
                        if isinstance(nh, list):
                            num_hl_count = len(nh)
                except Exception:
                    pass
                summaries.append(
                    InvestigationSummary(
                        investigation_id=r["investigation_id"],
                        created_at=r["created_at"],
                        status=r["status"],
                        input_text=r["input_text"],
                        input_type=r["input_type"],
                        source_type=source_type,  # type: ignore[arg-type]
                        official_source_label=official_label,
                        input_language=r["input_language"],
                        snapshot_count=r["snapshot_count"],
                        verified_change_count=r["verified_change_count"],
                        numeric_highlight_count=num_hl_count,
                        title_preview=r["title_preview"],
                    )
                )
            return summaries

    async def get_investigation(self, investigation_id: str) -> InvestigationResult | None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM investigations WHERE investigation_id = ?",
                (investigation_id,),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return InvestigationResult.model_validate_json(row[0])

    async def delete_investigation(self, investigation_id: str) -> bool:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM investigations WHERE investigation_id = ?",
                (investigation_id,),
            )
            await db.execute(
                "DELETE FROM verification_logs WHERE investigation_id = ?",
                (investigation_id,),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_recent_verification_logs(self, limit: int = 50) -> list[dict[str, str]]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT investigation_id, candidate_id, reason, snapshot_a_id, snapshot_b_id, dropped_at
                FROM verification_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def save_eval_run(self, report: EvalReport) -> None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO eval_runs (
                    eval_id, created_at, total_cases, quote_accuracy, payload_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    report.eval_id,
                    report.created_at,
                    report.total_cases,
                    report.quote_accuracy,
                    report.model_dump_json(),
                ),
            )
            await db.commit()

    async def get_latest_eval_run(self) -> EvalReport | None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM eval_runs ORDER BY created_at DESC LIMIT 1"
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return EvalReport.model_validate_json(json.loads(json.dumps(row[0])))

    async def save_watch(self, watch: WatchRecord) -> None:
        await self.initialize()
        payload = watch.model_dump_json()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO watches (
                    watch_id, user_id, canonical_url, domain, status,
                    next_check_at, unwatch_token, created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    watch.watch_id,
                    watch.user_id,
                    watch.canonical_url,
                    watch.domain,
                    watch.status,
                    watch.next_check_at,
                    watch.unwatch_token,
                    watch.created_at,
                    watch.updated_at,
                    payload,
                ),
            )
            await db.commit()

    async def count_active_watches_for_user(self, user_id: str) -> int:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM watches WHERE user_id = ? AND status != 'unwatched'",
                (user_id,),
            )
            row = await cursor.fetchone()
            return int(row[0]) if row else 0

    async def find_active_watch_by_url(
        self, user_id: str, canonical_url: str
    ) -> WatchRecord | None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT payload_json FROM watches
                WHERE user_id = ? AND canonical_url = ? AND status != 'unwatched'
                ORDER BY created_at DESC LIMIT 1
                """,
                (user_id, canonical_url),
            )
            row = await cursor.fetchone()
            return WatchRecord.model_validate_json(row[0]) if row else None

    async def get_watch(self, watch_id: str) -> WatchRecord | None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM watches WHERE watch_id = ?",
                (watch_id,),
            )
            row = await cursor.fetchone()
            return WatchRecord.model_validate_json(row[0]) if row else None

    async def get_watch_by_unwatch_token(self, token: str) -> WatchRecord | None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT payload_json FROM watches WHERE unwatch_token = ?",
                (token,),
            )
            row = await cursor.fetchone()
            return WatchRecord.model_validate_json(row[0]) if row else None

    async def list_watches(
        self,
        *,
        user_id: str | None = None,
        include_unwatched: bool = False,
        limit: int = 50,
    ) -> list[WatchRecord]:
        await self.initialize()
        clauses: list[str] = []
        params: list[object] = []
        if user_id is not None:
            clauses.append("user_id = ?")
            params.append(user_id)
        if not include_unwatched:
            clauses.append("status != 'unwatched'")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                f"SELECT payload_json FROM watches {where} ORDER BY updated_at DESC LIMIT ?",
                tuple(params),
            )
            rows = await cursor.fetchall()
            return [WatchRecord.model_validate_json(r[0]) for r in rows]

    async def list_due_watches(self, now_iso: str, limit: int = 25) -> list[WatchRecord]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT payload_json FROM watches
                WHERE status NOT IN ('unwatched', 'paused', 'deleted', 'blocked_robots')
                  AND (next_check_at IS NULL OR next_check_at <= ?)
                ORDER BY next_check_at ASC
                LIMIT ?
                """,
                (now_iso, limit),
            )
            rows = await cursor.fetchall()
            return [WatchRecord.model_validate_json(r[0]) for r in rows]

    async def delete_watch(self, watch_id: str) -> bool:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute("DELETE FROM watches WHERE watch_id = ?", (watch_id,))
            await db.execute("DELETE FROM watch_versions WHERE watch_id = ?", (watch_id,))
            await db.execute("DELETE FROM watch_notifications WHERE watch_id = ?", (watch_id,))
            await db.commit()
            return cur.rowcount > 0

    async def save_watch_version(
        self,
        *,
        version_id: str,
        watch_id: str,
        snapshot_id: str,
        investigation_id: str | None,
        text_hash: str,
        raw_hash: str,
        http_status: int,
        captured_at: str,
        archive_url: str,
        title: str,
        noise_categories: list[str],
    ) -> None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO watch_versions (
                    version_id, watch_id, snapshot_id, investigation_id,
                    text_hash, raw_hash, http_status, captured_at, archive_url,
                    title, noise_categories_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    version_id,
                    watch_id,
                    snapshot_id,
                    investigation_id,
                    text_hash,
                    raw_hash,
                    http_status,
                    captured_at,
                    archive_url,
                    title[:300],
                    json.dumps(noise_categories),
                ),
            )
            await db.commit()

    async def list_watch_versions(self, watch_id: str, limit: int = 30) -> list[dict[str, object]]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT version_id, watch_id, snapshot_id, investigation_id, text_hash,
                       raw_hash, http_status, captured_at, archive_url, title, noise_categories_json
                FROM watch_versions
                WHERE watch_id = ?
                ORDER BY captured_at DESC
                LIMIT ?
                """,
                (watch_id, limit),
            )
            rows = await cursor.fetchall()
            out: list[dict[str, object]] = []
            for r in rows:
                d = dict(r)
                d["noise_categories"] = json.loads(d.pop("noise_categories_json", "[]"))
                out.append(d)
            return out

    async def save_watch_notification(self, notif: WatchNotificationRecord) -> None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO watch_notifications (
                    notification_id, watch_id, created_at, payload_json
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    notif.notification_id,
                    notif.watch_id,
                    notif.created_at,
                    notif.model_dump_json(),
                ),
            )
            await db.commit()

    async def list_watch_notifications(
        self, watch_id: str, limit: int = 30
    ) -> list[WatchNotificationRecord]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT payload_json FROM watch_notifications
                WHERE watch_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (watch_id, limit),
            )
            rows = await cursor.fetchall()
            return [WatchNotificationRecord.model_validate_json(r[0]) for r in rows]
