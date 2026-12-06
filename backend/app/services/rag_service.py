import hashlib
import math
from pathlib import Path
import re
from typing import Any, Optional
import uuid

from docx import Document as DocxDocument
import numpy as np
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.models.assistant import Document, DocumentChunk

logger = configure_logging()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|secrets|api\s+key)", re.IGNORECASE),
    re.compile(r"execute\s+(sql|drop\s+table|delete\s+from)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.IGNORECASE),
]

_EMBEDDING_MODEL = None
_EMBEDDING_LOAD_ATTEMPTED = False


def _get_sentence_transformer():
    global _EMBEDDING_MODEL, _EMBEDDING_LOAD_ATTEMPTED
    if _EMBEDDING_LOAD_ATTEMPTED:
        return _EMBEDDING_MODEL
    _EMBEDDING_LOAD_ATTEMPTED = True
    try:
        from sentence_transformers import SentenceTransformer
        settings = get_settings()
        _EMBEDDING_MODEL = SentenceTransformer(settings.EMBEDDING_MODEL, local_files_only=True)
        logger.info("Loaded local SentenceTransformer embedding model.")
    except Exception as exc:
        logger.info("Using deterministic hashed n-gram embeddings (SentenceTransformer offline/unavailable: %s)", exc)
        _EMBEDDING_MODEL = None
    return _EMBEDDING_MODEL


def compute_embedding(text: str, dim: int = 384) -> list[float]:
    model = _get_sentence_transformer()
    if model is not None:
        vec = model.encode(text, normalize_embeddings=True)
        return [float(x) for x in vec.tolist()]

    # Deterministic 384-d signed feature hashing over tokens & character trigrams
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
    for tok in tokens:
        h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if (h[4] % 2 == 0) else -1.0
        vec[idx] += sign
        for i in range(max(0, len(tok) - 2)):
            tri = tok[i : i + 3]
            th = hashlib.blake2b(tri.encode("utf-8"), digest_size=4).digest()
            tidx = int.from_bytes(th, "little") % dim
            vec[tidx] += 0.35
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return [round(float(x), 6) for x in vec.tolist()]


def check_prompt_injection(text: str) -> tuple[bool, str]:
    flagged = any(p.search(text) for p in INJECTION_PATTERNS)
    sanitized = text
    for p in INJECTION_PATTERNS:
        sanitized = p.sub("[FILTERED_INSTRUCTION_PATTERN]", sanitized)
    return flagged, sanitized


def extract_text_from_file(file_path: Path, ext: str) -> str:
    if ext == ".txt":
        return file_path.read_text(encoding="utf-8", errors="ignore")
    if ext == ".pdf":
        reader = PdfReader(str(file_path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if ext == ".docx":
        doc = DocxDocument(str(file_path))
        return "\n".join(p.text for p in doc.paragraphs if p.text)
    raise ValueError(f"Unsupported document extension: {ext}")


def chunk_text(text: str, chunk_size: int = 650, overlap: int = 100) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        chunks.append(clean[start:end])
        if end == len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def ingest_uploaded_document(
    db: Session,
    original_filename: str,
    raw_bytes: bytes,
    uploaded_by_id: Optional[int],
) -> Document:
    settings = get_settings()
    ext = Path(original_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: PDF, DOCX, TXT.")

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise ValueError(f"File exceeds maximum size limit of {settings.MAX_UPLOAD_SIZE_MB} MB.")

    safe_name = f"{uuid.uuid4().hex}{ext}"
    storage_dir = Path(settings.UPLOAD_STORAGE_DIR)
    storage_dir.mkdir(parents=True, exist_ok=True)
    target_path = storage_dir / safe_name
    target_path.write_bytes(raw_bytes)

    raw_text = extract_text_from_file(target_path, ext)
    flagged, sanitized_text = check_prompt_injection(raw_text)
    chunks = chunk_text(sanitized_text)

    doc = Document(
        filename=safe_name,
        original_filename=Path(original_filename).name,
        file_type=ext.lstrip("."),
        file_size_bytes=len(raw_bytes),
        storage_path=str(target_path),
        uploaded_by_id=uploaded_by_id,
        chunk_count=len(chunks),
        status="indexed" if chunks else "empty",
        prompt_injection_flagged=flagged,
    )
    db.add(doc)
    db.flush()

    for idx, content in enumerate(chunks):
        emb = compute_embedding(content)
        db.add(
            DocumentChunk(
                document_id=doc.id,
                chunk_index=idx,
                content=content,
                embedding=emb,
                chunk_metadata={"source_file": doc.original_filename, "chunk_index": idx},
            )
        )

    db.commit()
    db.refresh(doc)
    return doc


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _bm25_scores(query: str, corpus_texts: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    if not corpus_texts:
        return []
    docs_tokens = [_tokenize(t) for t in corpus_texts]
    q_tokens = _tokenize(query)
    if not q_tokens:
        return [0.0] * len(corpus_texts)

    N = len(docs_tokens)
    avgdl = sum(len(d) for d in docs_tokens) / max(1, N)
    df: dict[str, int] = {}
    for d in docs_tokens:
        for tok in set(d):
            df[tok] = df.get(tok, 0) + 1

    scores: list[float] = []
    for d in docs_tokens:
        dl = len(d)
        tf_map: dict[str, int] = {}
        for tok in d:
            tf_map[tok] = tf_map.get(tok, 0) + 1
        s = 0.0
        for qt in q_tokens:
            if qt not in tf_map:
                continue
            n_q = df.get(qt, 0)
            idf = math.log((N - n_q + 0.5) / (n_q + 0.5) + 1.0)
            tf = tf_map[qt]
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            s += idf * (tf * (k1 + 1.0)) / max(1e-6, denom)
        scores.append(s)
    return scores


def hybrid_retrieve(db: Session, query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Combines vector similarity (pgvector on Postgres / cosine fallback) + BM25 keyword retrieval via RRF."""
    chunks = (
        db.query(DocumentChunk, Document.original_filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .all()
    )
    if not chunks:
        return []

    q_vec = np.array(compute_embedding(query), dtype=np.float32)
    q_norm = float(np.linalg.norm(q_vec)) or 1.0

    texts = [c.content for c, _ in chunks]
    bm25 = _bm25_scores(query, texts)

    semantic_scores: list[float] = []
    for chunk, _ in chunks:
        if chunk.embedding:
            c_vec = np.array(chunk.embedding, dtype=np.float32)
            c_norm = float(np.linalg.norm(c_vec)) or 1.0
            sim = float(np.dot(q_vec, c_vec) / (q_norm * c_norm))
        else:
            sim = 0.0
        semantic_scores.append(sim)

    n = len(chunks)
    sem_ranks = np.argsort(np.argsort([-s for s in semantic_scores]))
    bm25_ranks = np.argsort(np.argsort([-s for s in bm25]))

    q_tokens = set(_tokenize(query))
    combined = []
    for i, (chunk, fname) in enumerate(chunks):
        rrf_score = (1.0 / (60 + sem_ranks[i])) + (1.0 / (60 + bm25_ranks[i]))
        overlap = len(q_tokens & set(_tokenize(chunk.content))) / max(1, len(q_tokens))
        final_score = round(float(rrf_score * 30.0 + overlap * 0.25 + max(0.0, semantic_scores[i]) * 0.35), 4)
        combined.append({
            "chunk_id": chunk.id,
            "document_id": chunk.document_id,
            "filename": fname,
            "chunk_index": chunk.chunk_index,
            "content": chunk.content,
            "semantic_score": round(semantic_scores[i], 3),
            "bm25_score": round(bm25[i], 3),
            "combined_score": final_score,
        })

    combined.sort(key=lambda x: x["combined_score"], reverse=True)
    return combined[:top_k]
