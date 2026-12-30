"""Load data/products.csv (safe to repeat). Run: python -m app.database.seed"""
import csv
import json

from sqlalchemy.dialects.postgresql import insert

from app.database.models import Product, get_engine


def seed(engine, path="data/products.csv"):
    with open(path, newline="", encoding="utf-8") as f, engine.begin() as conn:
        for row in csv.DictReader(f):
            row["specifications"] = json.loads(row["specifications"])
            conn.execute(insert(Product).values(**row)
                         .on_conflict_do_update(index_elements=["name"], set_=row))


if __name__ == "__main__":
    seed(get_engine())
