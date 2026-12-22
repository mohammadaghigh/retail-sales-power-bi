"""Create the synthetic sales data behind the Power BI report.

A fictional retailer with 12 stores in four regions, 2024 and 2025. The output is a small
star schema: one sales fact, one monthly target fact and three dimensions (date, product, store).
Everything is random and seeded, so the files are the same on every run.
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 11
OUT = Path(__file__).parent / "data"

# products, median price, margin, yearly growth
CATEGORIES = {
    "Kitchen": (14, 38, 0.41, 1.10),
    "Furniture": (10, 165, 0.29, 0.93),
    "Lighting": (9, 46, 0.45, 1.16),
    "Textiles": (12, 27, 0.48, 1.04),
    "Garden": (9, 58, 0.36, 1.02),
}
REGIONS = {"North": 1.00, "South": 0.90, "East": 1.05, "West": 1.12}
SEASON = np.array([0.82, 0.80, 0.92, 0.98, 1.02, 1.00, 0.94, 0.93, 1.00, 1.05, 1.24, 1.30])


def make_products(rng):
    rows = []
    for category, (count, price, margin, _) in CATEGORIES.items():
        for i in range(1, count + 1):
            unit_price = round(price * rng.lognormal(0, 0.45), 2)
            unit_cost = round(unit_price * (1 - np.clip(rng.normal(margin, 0.05), 0.1, 0.7)), 2)
            rows.append((f"{category} item {i:02d}", category, unit_price, unit_cost))
    products = pd.DataFrame(rows, columns=["ProductName", "Category", "UnitPrice", "UnitCost"])
    products.insert(0, "ProductKey", range(1, len(products) + 1))
    return products


def make_stores(rng):
    rows = [(f"{region} {i}", region, round(rng.uniform(0.7, 1.4), 3)) for region in REGIONS for i in (1, 2, 3)]
    stores = pd.DataFrame(rows, columns=["StoreName", "Region", "_size"])
    stores.insert(0, "StoreKey", range(1, len(stores) + 1))
    return stores


def make_sales(rng, products, stores, n=60000):
    dates = pd.date_range("2024-01-01", "2025-12-31")
    weight = SEASON[dates.month - 1] * np.where(dates.dayofweek >= 5, 1.35, 1.0)
    date = rng.choice(dates.to_numpy(), size=n, p=weight / weight.sum())
    is_2025 = pd.DatetimeIndex(date).year == 2025

    category_weight = {"Kitchen": 1.3, "Furniture": 0.6, "Lighting": 0.9, "Textiles": 1.4, "Garden": 0.8}
    p = products["Category"].map(category_weight).to_numpy() * rng.lognormal(0, 0.5, len(products))
    product = products.iloc[rng.choice(len(products), size=n, p=p / p.sum())].reset_index(drop=True)
    s = stores["_size"].to_numpy()
    store = stores.iloc[rng.choice(len(stores), size=n, p=s / s.sum())].reset_index(drop=True)

    # growth is applied by dropping rows, so quantities stay whole numbers
    category_growth = product["Category"].map(lambda c: CATEGORIES[c][3]).to_numpy()
    region_growth = store["Region"].map(REGIONS).to_numpy()
    keep_share = np.where(is_2025, category_growth * region_growth, 1.0) / 1.35
    keep = rng.random(n) < keep_share

    quantity = 1 + rng.poisson(0.9, n)
    # deeper furniture discounts in 2025
    heavy = is_2025 & (product["Category"].to_numpy() == "Furniture")
    discount = np.where(heavy, rng.choice([0, 0.10, 0.20, 0.30], n, p=[0.35, 0.25, 0.25, 0.15]),
                        rng.choice([0, 0.05, 0.10, 0.20], n, p=[0.70, 0.12, 0.12, 0.06]))
    sales = pd.DataFrame(
        {
            "OrderDate": date,
            "ProductKey": product["ProductKey"],
            "StoreKey": store["StoreKey"],
            "Quantity": quantity,
            "DiscountRate": discount,
            "SalesAmount": np.round(quantity * product["UnitPrice"] * (1 - discount), 2),
            "CostAmount": np.round(quantity * product["UnitCost"], 2),
        }
    )[keep]
    sales = sales.sort_values(["OrderDate", "StoreKey"]).reset_index(drop=True)
    sales.insert(0, "SalesKey", range(1, len(sales) + 1))
    return sales


def make_targets(rng, sales, stores):
    """Monthly target per store: last year's sales plus 5% (2024 targets sit near actuals)."""
    month = sales["OrderDate"].dt.to_period("M").dt.to_timestamp()
    actual = sales.groupby([month.rename("Month"), "StoreKey"])["SalesAmount"].sum().reset_index()
    first = actual[actual["Month"].dt.year == 2024]
    t24 = first.assign(TargetAmount=first["SalesAmount"] * rng.normal(1.0, 0.05, len(first)))
    t25 = first.assign(Month=first["Month"] + pd.DateOffset(years=1), TargetAmount=first["SalesAmount"] * 1.05)
    targets = pd.concat([t24, t25])[["Month", "StoreKey", "TargetAmount"]]
    targets["TargetAmount"] = targets["TargetAmount"].round(-1)
    return targets


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    OUT.mkdir(exist_ok=True)
    products, stores = make_products(rng), make_stores(rng)
    sales = make_sales(rng, products, stores)
    targets = make_targets(rng, sales, stores)
    dates = pd.DataFrame({"Date": pd.date_range("2024-01-01", "2025-12-31")})
    dates["Year"] = dates["Date"].dt.year
    dates["MonthNumber"] = dates["Date"].dt.month
    dates["Month"] = dates["Date"].dt.strftime("%b")
    dates.to_csv(OUT / "dates.csv", index=False, date_format="%Y-%m-%d")
    products.to_csv(OUT / "products.csv", index=False)
    stores.drop(columns="_size").to_csv(OUT / "stores.csv", index=False)
    sales.to_csv(OUT / "sales.csv", index=False, date_format="%Y-%m-%d")
    targets.to_csv(OUT / "targets.csv", index=False, date_format="%Y-%m-%d")
    print(len(sales), "sales rows,", len(products), "products,", len(stores), "stores")
