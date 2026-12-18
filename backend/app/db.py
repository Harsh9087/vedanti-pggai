import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, List, Optional

from .schemas import DocumentMetadata, InteractionLog


class Database:
    """Lightweight SQLite store for RAG document metadata and interaction logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    standard TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    language TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    uploaded_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS interaction_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    language TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    action TEXT NOT NULL,
                    transcript TEXT NOT NULL,
                    reply TEXT NOT NULL,
                    sources_json TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL
                )
                """
            )

    def add_document(self, doc: DocumentMetadata) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, standard, subject, language,
                    chunk_count, file_size_bytes, uploaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.id,
                    doc.filename,
                    doc.standard,
                    doc.subject,
                    doc.language,
                    doc.chunk_count,
                    doc.file_size_bytes,
                    doc.uploaded_at.isoformat(),
                ),
            )

    def list_documents(self) -> List[DocumentMetadata]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM documents ORDER BY uploaded_at DESC"
            ).fetchall()
        return [
            DocumentMetadata(
                id=row["id"],
                filename=row["filename"],
                standard=row["standard"],
                subject=row["subject"],
                language=row["language"],
                chunk_count=row["chunk_count"],
                file_size_bytes=row["file_size_bytes"],
                uploaded_at=datetime.fromisoformat(row["uploaded_at"]),
            )
            for row in rows
        ]

    def get_document(self, doc_id: str) -> Optional[DocumentMetadata]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE id = ?", (doc_id,)
            ).fetchone()
        if not row:
            return None
        return DocumentMetadata(
            id=row["id"],
            filename=row["filename"],
            standard=row["standard"],
            subject=row["subject"],
            language=row["language"],
            chunk_count=row["chunk_count"],
            file_size_bytes=row["file_size_bytes"],
            uploaded_at=datetime.fromisoformat(row["uploaded_at"]),
        )

    def delete_document(self, doc_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return cur.rowcount > 0

    def add_log(
        self,
        *,
        source: str,
        language: str,
        intent: str,
        action: str,
        transcript: str,
        reply: str,
        sources: List[str],
        latency_ms: int,
    ) -> InteractionLog:
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO interaction_logs (
                    created_at, source, language, intent, action,
                    transcript, reply, sources_json, latency_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now.isoformat(),
                    source,
                    language,
                    intent,
                    action,
                    transcript,
                    reply,
                    json.dumps(sources),
                    latency_ms,
                ),
            )
            log_id = int(cur.lastrowid)
        return InteractionLog(
            id=log_id,
            created_at=now,
            source=source,
            language=language,
            intent=intent,
            action=action,
            transcript=transcript,
            reply=reply,
            sources=sources,
            latency_ms=latency_ms,
        )

    def list_logs(self, limit: int = 50) -> List[InteractionLog]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM interaction_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            InteractionLog(
                id=row["id"],
                created_at=datetime.fromisoformat(row["created_at"]),
                source=row["source"],
                language=row["language"],
                intent=row["intent"],
                action=row["action"],
                transcript=row["transcript"],
                reply=row["reply"],
                sources=json.loads(row["sources_json"]),
                latency_ms=row["latency_ms"],
            )
            for row in rows
        ]
