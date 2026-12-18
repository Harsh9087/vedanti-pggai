import io
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import chromadb
from docx import Document as DocxDocument
from google import genai
from pypdf import PdfReader

from ..config import Settings
from ..db import Database
from ..schemas import DocumentMetadata

logger = logging.getLogger(__name__)


@dataclass
class RetrievedChunk:
    text: str
    filename: str
    standard: str
    subject: str
    score: float


def extract_text_from_file(filename: str, content: bytes) -> str:
    """Extract UTF-8 text from PDF, DOCX, or plain text/markdown files."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(f"[Page {idx}]\n{txt}")
        return "\n\n".join(pages)

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(content))
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paras)

    if ext in {".txt", ".md", ".csv"}:
        return content.decode("utf-8", errors="replace").strip()

    raise ValueError(f"Unsupported file type '{ext}'. Allowed: .pdf, .docx, .txt, .md")


def chunk_text(text: str, chunk_size: int = 850, overlap: int = 150) -> List[str]:
    """Split text into overlapping chunks respecting paragraph/sentence boundaries."""
    normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not normalized:
        return []

    chunks: List[str] = []
    start = 0
    length = len(normalized)

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            # Prefer splitting on newline, period, danda (।), or space
            best_break = -1
            for sep in ("\n", "। ", ". ", "? ", "! ", " "):
                pos = normalized.rfind(sep, start + chunk_size // 2, end)
                if pos != -1:
                    best_break = pos + len(sep)
                    break
            if best_break > start:
                end = best_break

        piece = normalized[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= length:
            break
        start = max(end - overlap, start + 1)

    return chunks


class RAGService:
    """Manages document ingestion, Gemini embeddings, and ChromaDB retrieval."""

    COLLECTION_NAME = "vedanti_school_docs"

    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._client: Optional[genai.Client] = None
        self.chroma = chromadb.PersistentClient(path=str(settings.chroma_dir))
        self.collection = self.chroma.get_or_create_collection(
            name=self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def _genai_client(self) -> genai.Client:
        if not self.settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        if self._client is None:
            self._client = genai.Client(api_key=self.settings.gemini_api_key)
        return self._client

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        client = self._genai_client()
        embeddings: List[List[float]] = []
        batch_size = 50
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            res = client.models.embed_content(
                model=self.settings.gemini_embed_model,
                contents=batch,
            )
            for emb in res.embeddings:
                embeddings.append(list(emb.values))
        return embeddings

    def ingest_document(
        self,
        *,
        filename: str,
        content: bytes,
        standard: str = "All",
        subject: str = "General",
        language: str = "multi",
    ) -> DocumentMetadata:
        raw_text = extract_text_from_file(filename, content)
        chunks = chunk_text(raw_text)
        if not chunks:
            raise ValueError("No readable text could be extracted from the uploaded file.")

        doc_id = str(uuid.uuid4())[:12]
        saved_path = self.settings.uploads_dir / f"{doc_id}_{Path(filename).name}"
        saved_path.write_bytes(content)

        embeddings = self._embed_texts(chunks)
        ids = [f"{doc_id}_{idx}" for idx in range(len(chunks))]
        metadatas = [
            {
                "doc_id": doc_id,
                "filename": filename,
                "standard": standard,
                "subject": subject,
                "language": language,
                "chunk_index": idx,
            }
            for idx in range(len(chunks))
        ]

        self.collection.add(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        meta = DocumentMetadata(
            id=doc_id,
            filename=filename,
            standard=standard,
            subject=subject,
            language=language,
            chunk_count=len(chunks),
            file_size_bytes=len(content),
            uploaded_at=datetime.now(timezone.utc),
        )
        self.db.add_document(meta)
        return meta

    def delete_document(self, doc_id: str) -> bool:
        existing = self.db.get_document(doc_id)
        if not existing:
            return False

        self.collection.delete(where={"doc_id": doc_id})
        for path in self.settings.uploads_dir.glob(f"{doc_id}_*"):
            path.unlink(missing_ok=True)
        return self.db.delete_document(doc_id)

    def retrieve(
        self,
        query: str,
        *,
        standard: Optional[str] = None,
        top_k: int = 4,
    ) -> List[RetrievedChunk]:
        if not query.strip() or self.collection.count() == 0:
            return []

        query_embedding = self._embed_texts([query])[0]

        where_filter = None
        if standard and standard != "All":
            where_filter = {
                "$or": [
                    {"standard": standard},
                    {"standard": "All"},
                ]
            }

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, self.collection.count()),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        retrieved: List[RetrievedChunk] = []
        for text, meta, dist in zip(docs, metas, distances):
            similarity = max(0.0, 1.0 - float(dist))
            retrieved.append(
                RetrievedChunk(
                    text=text,
                    filename=meta.get("filename", "Unknown"),
                    standard=meta.get("standard", "All"),
                    subject=meta.get("subject", "General"),
                    score=round(similarity, 3),
                )
            )
        return retrieved
