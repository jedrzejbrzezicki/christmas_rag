from alembic import op

from app.database.models import Base

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Initial schema only. Later changes need explicit op.* migrations.
    Base.metadata.create_all(op.get_bind())
    op.execute("CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops)")


def downgrade():
    Base.metadata.drop_all(op.get_bind())
