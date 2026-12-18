"""Async SQLite persistence for ATHAR AI investigations, snapshots, verification logs, and eval runs."""

from __future__ import annotations

import json
from pathlib import Path

import aiosqlite

from app.config import Settings, get_settings
from app.schemas import EvalReport, InvestigationResult, InvestigationSummary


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
                       input_language, snapshot_count, verified_change_count, title_preview
                FROM investigations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = await cursor.fetchall()
            return [
                InvestigationSummary(
                    investigation_id=r["investigation_id"],
                    created_at=r["created_at"],
                    status=r["status"],
                    input_text=r["input_text"],
                    input_type=r["input_type"],
                    input_language=r["input_language"],
                    snapshot_count=r["snapshot_count"],
                    verified_change_count=r["verified_change_count"],
                    title_preview=r["title_preview"],
                )
                for r in rows
            ]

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
