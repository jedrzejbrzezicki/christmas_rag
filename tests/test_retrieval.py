from pathlib import Path

from sqlalchemy.orm import Session

from app.database.seed import seed
from app.ingestion import sync
from app.retrieval.search import bm25_search, hybrid_search, rrf, vector_search
from app.retrieval.sql_tools import average_price_by_category, find_products
from tests.test_sync import SOURCE, engine, fake_embed, pytestmark  # noqa: F401


def test_rrf_rewards_agreement():
    a, b, c = ({"id": i} for i in (1, 2, 3))
    assert [r["id"] for r in rrf([[a, b], [b, c]], 3)] == [2, 1, 3]


def test_search(engine):  # noqa: F811
    sync.sync(engine, Path(SOURCE).parent, fake_embed)
    with Session(engine) as s:
        assert bm25_search(s, "factory reset button")[0]["section"] == "Factory reset"
        assert bm25_search(s, "zebra") == []
        assert len(vector_search(s, "anything", 3, fake_embed)) == 3
        assert len(hybrid_search(s, "factory reset", 3, fake_embed)) == 3


def test_sql_tools(engine):  # noqa: F811
    seed(engine)
    with Session(engine) as s:
        names = [p["name"] for p in find_products(s, "routers", 500, "6", in_stock=True)]
        assert {"AX200 Router", "BX100 Router"} <= set(names)
        assert find_products(s, category="x' OR '1'='1") == []
        assert "switches" in average_price_by_category(s)
