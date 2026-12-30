"""Make the database match the document folder. Run: python -m app.ingestion.sync"""
import hashlib
import logging
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document, Product, get_engine
from app.ingestion.embedding import MODEL_NAME, embed
from app.ingestion.parsing import chunk, extract_lines

# Bump the suffix when parsing or chunking changes, to force reprocessing.
PIPELINE_VERSION = f"{MODEL_NAME}|sections-v1"
log = logging.getLogger("sync")


def find_product_id(session: Session, path: Path) -> int | None:
    model = path.stem.split("_")[0]  # AX200_manual -> AX200
    return session.scalar(select(Product.id).where(Product.name.startswith(model + " ")))


def sync_file(session: Session, path: Path, key: str, embed_fn) -> str:
    """Runs inside one transaction, so any exception keeps the old version."""
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    doc = session.scalar(select(Document).where(Document.file_path == key))
    if doc and (doc.content_hash, doc.pipeline_version) == (digest, PIPELINE_VERSION):
        doc.status, doc.last_error, doc.last_synced_at = "indexed", None, func.now()
        doc.product_id = find_product_id(session, path)
        return "unchanged"

    pieces = chunk(extract_lines(data))
    vectors = embed_fn([p["content"] for p in pieces])

    outcome = "modified" if doc and doc.version else "new"
    if not doc:
        doc = Document(file_path=key, version=0, status="indexed")
        session.add(doc)
        session.flush()
    session.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    session.add_all(Chunk(document_id=doc.id, chunk_index=i, content=p["content"],
                          meta=p["meta"], embedding=v)
                    for i, (p, v) in enumerate(zip(pieces, vectors, strict=True)))
    doc.product_id = find_product_id(session, path)
    doc.content_hash, doc.pipeline_version = digest, PIPELINE_VERSION
    doc.version += 1
    doc.status, doc.last_error = "indexed", None
    doc.updated_at = doc.last_synced_at = func.now()
    return outcome


def record_failure(engine, key: str, error: str):
    with Session(engine) as session, session.begin():
        doc = session.scalar(select(Document).where(Document.file_path == key))
        if not doc:
            doc = Document(file_path=key)
            session.add(doc)
        doc.status, doc.last_error, doc.last_synced_at = "failed", error, func.now()


def sync(engine, folder: Path, embed_fn=embed) -> dict[str, str]:
    if not folder.is_dir():  # a wrong path must not delete the whole index
        raise FileNotFoundError(folder)
    files = {p.name: p for p in sorted(folder.iterdir()) if p.suffix.lower() == ".pdf"}
    results = {}
    for key, path in files.items():
        try:
            with Session(engine) as session, session.begin():
                results[key] = sync_file(session, path, key, embed_fn)
        except Exception as exc:
            log.exception("Failed to process %s", key)
            record_failure(engine, key, str(exc))
            results[key] = "failed"
    with Session(engine) as session, session.begin():
        for doc in session.scalars(select(Document)):
            if doc.file_path not in files:
                session.delete(doc)  # chunks go with it (ON DELETE CASCADE)
                results[doc.file_path] = "deleted"
    for key, outcome in results.items():
        log.info("%s: %s", key, outcome)
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    outcomes = sync(get_engine(), Path("data/documents"))
    raise SystemExit(1 if "failed" in outcomes.values() else 0)
