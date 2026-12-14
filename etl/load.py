import hashlib
import json
from decimal import Decimal
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection
from app.database import engine
from app.utils.logger import get_logger

logger = get_logger("load")

TABLES = [
    ("products", ["product_id"],
     ["product_id", "name", "category", "brand", "price", "discount_percentage",
      "rating", "stock", "discounted_price", "stock_value", "availability"]),
    ("customers", ["customer_id"],
     ["customer_id", "first_name", "last_name", "full_name", "email",
      "phone", "city", "state", "country"]),
    ("carts", ["cart_id"],
     ["cart_id", "customer_id", "total_quantity", "cart_total"]),
    ("cart_items", ["cart_id", "product_id"],
     ["cart_id", "product_id", "customer_id", "quantity", "price",
      "discounted_price", "total"]),
]


def json_default(value: object) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def make_hash(row: dict, columns: list) -> str:
    values = {column: row[column] for column in columns}
    canonical = json.dumps(values, sort_keys=True, separators=(",", ":"), default=json_default)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def dataframe_to_rows(table: pd.DataFrame) -> list:
    cleaned = table.astype(object).where(table.notna(), None)
    return cleaned.to_dict("records")


def upsert_table(connection: Connection, table: str, key_columns: list,
                 columns: list, rows: list) -> dict:
    key_text = ", ".join(key_columns)
    all_columns = columns + ["record_hash"]

    existing = {}
    result = connection.execute(text("SELECT " + key_text + ", record_hash FROM " + table))
    for record in result:
        values = tuple(record)
        existing[values[:-1]] = values[-1]

    inserted = 0
    updated = 0
    unchanged = 0
    to_write = []
    for row in rows:
        row["record_hash"] = make_hash(row, columns)
        key = tuple(row[column] for column in key_columns)
        if key not in existing:
            inserted += 1
            to_write.append(row)
        elif existing[key] != row["record_hash"]:
            updated += 1
            to_write.append(row)
        else:
            unchanged += 1

    if to_write:
        column_list = ", ".join(all_columns)
        placeholders = ", ".join(":" + column for column in all_columns)
        update_list = ", ".join(column + " = EXCLUDED." + column
                                for column in all_columns if column not in key_columns)
        sql = ("INSERT INTO " + table + " (" + column_list + ") VALUES (" + placeholders + ") "
               "ON CONFLICT (" + key_text + ") DO UPDATE SET " + update_list
               + ", updated_at = CURRENT_TIMESTAMP")
        connection.execute(text(sql), to_write)

    return {"inserted": inserted, "updated": updated, "unchanged": unchanged}


def clear_tables(connection: Connection) -> None:
    for table in ["cart_items", "carts", "customers", "products"]:
        connection.execute(text("DELETE FROM " + table))


def save_commit_marker(connection: Connection, run_id: int, totals: dict) -> None:
    connection.execute(text(
        "UPDATE pipeline_runs SET load_committed_at = CURRENT_TIMESTAMP, "
        "inserted_count = :inserted, updated_count = :updated, unchanged_count = :unchanged "
        "WHERE run_id = :run_id"),
        {"inserted": totals["inserted"], "updated": totals["updated"],
         "unchanged": totals["unchanged"], "run_id": run_id})


def load_all(tables: dict, load_type: str = "INCREMENTAL", run_id: int | None = None) -> dict:
    totals = {"inserted": 0, "updated": 0, "unchanged": 0}
    with engine.begin() as connection:
        if load_type == "FULL":
            clear_tables(connection)
        for table, key_columns, columns in TABLES:
            rows = dataframe_to_rows(tables[table])
            result = upsert_table(connection, table, key_columns, columns, rows)
            logger.info("Loaded %s: %s", table, result)
            for name in totals:
                totals[name] += result[name]
        if run_id is not None:
            save_commit_marker(connection, run_id, totals)
    return totals