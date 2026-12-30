from alembic import context

from app.database.models import DATABASE_URL, get_engine

url = context.config.get_main_option("sqlalchemy.url") or DATABASE_URL
with get_engine(url).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
