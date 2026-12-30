"""Three ways to find chunks. Try: python -m app.retrieval.search "how do I reset AX200?" """
import re
import sys

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document, get_engine
from app.ingestion.embedding import embed

CANDIDATES = 10  # how many results each method hands to the fusion step
RRF_K = 60       # standard constant; softens the gap between rank 1 and rank 2


def _query():
    return select(Chunk.id, Chunk.content, Document.file_path, Chunk.meta).join(
        Document, Document.id == Chunk.document_id)


def _result(row, score: float) -> dict:
    return {"id": row.id, "file": row.file_path, "section": row.meta["section"],
            "content": row.content, "score": float(score)}


def vector_search(session: Session, question: str, k: int = 3, embed_fn=embed) -> list[dict]:
    """Closest in meaning. Score is cosine similarity (higher is better)."""
    distance = Chunk.embedding.cosine_distance(embed_fn([question])[0])
    rows = session.execute(_query().add_columns(distance.label("distance"))
                           .order_by(distance, Chunk.id).limit(k))
    return [_result(r, 1 - r.distance) for r in rows]


def tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def bm25_search(session: Session, question: str, k: int = 3) -> list[dict]:
    """Shared words, rare words counting more. Index is rebuilt per call, so never stale."""
    rows = session.execute(_query().order_by(Chunk.id)).all()
    if not rows:
        return []
    corpus = [tokenize(r.content) for r in rows]
    query = tokenize(question)
    scores = BM25Okapi(corpus).get_scores(query)
    matches = [(s, r) for s, r, words in zip(scores, rows, corpus) if set(query) & set(words)]
    matches.sort(key=lambda m: (-m[0], m[1].id))
    return [_result(r, s) for s, r in matches[:k]]


def rrf(rankings: list[list[dict]], k: int) -> list[dict]:
    """Reciprocal Rank Fusion: add 1 / (RRF_K + rank) over every list a chunk is in."""
    scores, found = {}, {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item["id"]] = scores.get(item["id"], 0) + 1 / (RRF_K + rank)
            found[item["id"]] = item
    best = sorted(scores, key=lambda i: (-scores[i], i))[:k]
    return [{**found[i], "score": scores[i]} for i in best]


def hybrid_search(session: Session, question: str, k: int = 3, embed_fn=embed) -> list[dict]:
    return rrf([vector_search(session, question, CANDIDATES, embed_fn),
                bm25_search(session, question, CANDIDATES)], k)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How do I reset the AX200?"
    with Session(get_engine()) as session:
        for name, search in [("vector", vector_search), ("bm25", bm25_search),
                             ("hybrid", hybrid_search)]:
            print(f"\n== {name}")
            for r in search(session, question):
                print(f"  {r['score']:.3f}  {r['file']} / {r['section']}")
