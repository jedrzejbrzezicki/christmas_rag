"""Fixed, parameterized product queries. Values are never pasted into SQL text."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Product, get_engine


def find_products(session: Session, category: str | None = None, max_price: float | None = None,
                  wifi: str | None = None, outdoor: bool | None = None,
                  in_stock: bool = False) -> list[dict]:
    query = select(Product).order_by(Product.price, Product.name)
    if category is not None:
        query = query.where(Product.category == category)
    if max_price is not None:
        query = query.where(Product.price < max_price)
    if wifi is not None:
        query = query.where(Product.specifications["wifi"].astext == wifi)
    if outdoor is not None:
        query = query.where(Product.specifications["outdoor"].as_boolean() == outdoor)
    if in_stock:
        query = query.where(Product.stock_quantity > 0)
    return [{"name": p.name, "category": p.category, "price": float(p.price),
             "stock": p.stock_quantity} for p in session.scalars(query)]


def average_price_by_category(session: Session) -> dict[str, float]:
    rows = session.execute(select(Product.category, func.round(func.avg(Product.price), 2))
                           .group_by(Product.category).order_by(Product.category))
    return {category: float(price) for category, price in rows}


if __name__ == "__main__":
    with Session(get_engine()) as session:
        print("Wi-Fi 6 routers under 500 PLN, in stock:")
        for p in find_products(session, "routers", 500, "6", in_stock=True):
            print(" ", p)
        print("Average price:", average_price_by_category(session))
