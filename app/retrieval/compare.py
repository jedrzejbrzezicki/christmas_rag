"""Recall@K for each method. Run: python -m app.retrieval.compare"""
import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.database.models import get_engine
from app.retrieval.search import bm25_search, hybrid_search, vector_search

if __name__ == "__main__":
    cases = json.loads(Path("evaluation/retrieval.json").read_text(encoding="utf-8"))
    with Session(get_engine()) as session:
        for name, search in [("vector", vector_search), ("bm25", bm25_search),
                             ("hybrid", hybrid_search)]:
            for k in (1, 3):
                hits = sum(any((r["file"], r["section"]) == (c["file"], c["section"])
                               for r in search(session, c["question"], k)) for c in cases)
                print(f"{name:7} Recall@{k}: {hits}/{len(cases)}")
