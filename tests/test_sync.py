"""Needs TEST_DATABASE_URL pointing at a throwaway database: its tables are dropped."""
import os
import shutil
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.database.models import Base, Chunk, Document, get_engine
from app.ingestion import sync as module

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
SOURCE = Path("data/documents/AX200_manual.pdf")


def fake_embed(texts):
    return [[1.0] + [0.0] * 383 for _ in texts]


@pytest.fixture
def engine():
    engine = get_engine(URL)
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", URL)
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


def state(engine):
    with Session(engine) as s:
        docs = s.execute(select(Document.file_path, Document.version, Document.status)
                         .order_by(Document.file_path)).all()
        return docs, s.scalars(select(Chunk.id).order_by(Chunk.id)).all()


def test_lifecycle(engine, tmp_path):
    target = tmp_path / SOURCE.name
    shutil.copy(SOURCE, target)
    run = lambda: module.sync(engine, tmp_path, fake_embed)[SOURCE.name]

    assert run() == "new"
    _, first = state(engine)
    assert len(first) == 5
    assert run() == "unchanged"
    assert state(engine)[1] == first

    target.write_bytes(SOURCE.read_bytes() + b"\n% changed")
    assert run() == "modified"
    docs, second = state(engine)
    assert docs[0].version == 2 and not set(first) & set(second)

    target.write_bytes(b"broken")
    assert run() == "failed"
    docs, after = state(engine)
    assert after == second and docs[0].status == "failed"

    target.unlink()
    assert run() == "deleted"
    assert state(engine) == ([], [])


def test_embedding_failure_keeps_old_chunks(engine, tmp_path):
    target = tmp_path / SOURCE.name
    shutil.copy(SOURCE, target)
    module.sync(engine, tmp_path, fake_embed)
    before = state(engine)[1]

    def boom(_):
        raise RuntimeError("model down")

    target.write_bytes(SOURCE.read_bytes() + b"\n% changed")
    assert module.sync(engine, tmp_path, boom)[SOURCE.name] == "failed"
    assert state(engine)[1] == before


def test_missing_folder_deletes_nothing(engine, tmp_path):
    with pytest.raises(FileNotFoundError):
        module.sync(engine, tmp_path / "nope", fake_embed)
