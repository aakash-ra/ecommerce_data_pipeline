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

BATCH_SIZE = 500


class EmptySourceError(Exception):
    pass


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


def stage_table(connection: Connection, table: str, columns: list, data: pd.DataFrame) -> None:
    stage = "stage_" + table
    all_columns = columns + ["record_hash"]
    connection.execute(text(
        "CREATE TEMP TABLE " + stage + " (LIKE " + table + " INCLUDING DEFAULTS) ON COMMIT DROP"))
    insert_sql = ("INSERT INTO " + stage + " (" + ", ".join(all_columns) + ") VALUES ("
                  + ", ".join(":" + column for column in all_columns) + ")")
    for start in range(0, len(data), BATCH_SIZE):
        rows = dataframe_to_rows(data.iloc[start:start + BATCH_SIZE])
        for row in rows:
            row["record_hash"] = make_hash(row, columns)
        connection.execute(text(insert_sql), rows)


def merge_table(connection: Connection, table: str, key_columns: list, columns: list, staged_count: int) -> dict:
    stage = "stage_" + table
    all_columns = columns + ["record_hash"]
    column_list = ", ".join(all_columns)
    select_list = ", ".join("s." + column for column in all_columns)
    same_key = " AND ".join("t." + column + " = s." + column for column in key_columns)
    set_list = ", ".join(column + " = s." + column for column in all_columns if column not in key_columns)

    inserted = connection.execute(text(
        "INSERT INTO " + table + " (" + column_list + ") "
        "SELECT " + select_list + " FROM " + stage + " s "
        "WHERE NOT EXISTS (SELECT 1 FROM " + table + " t WHERE " + same_key + ")")).rowcount
    updated = connection.execute(text(
        "UPDATE " + table + " t SET " + set_list + ", updated_at = CURRENT_TIMESTAMP "
        "FROM " + stage + " s WHERE " + same_key + " AND t.record_hash <> s.record_hash")).rowcount
    return {"inserted": inserted, "updated": updated, "unchanged": staged_count - inserted - updated}


def clear_tables(connection: Connection) -> None:
    for table in ["cart_items", "carts", "customers", "products"]:
        connection.execute(text("DELETE FROM " + table))


def check_not_empty(connection: Connection, table: str, staged_count: int) -> None:
    if staged_count > 0:
        return
    has_rows = connection.execute(text("SELECT EXISTS (SELECT 1 FROM " + table + ")")).scalar()
    if has_rows:
        raise EmptySourceError("Source returned 0 valid " + table + ", but the database has some. Nothing was deleted")


def delete_missing(connection: Connection, table: str, key_columns: list) -> int:
    stage = "stage_" + table
    same_key = " AND ".join("t." + column + " = s." + column for column in key_columns)
    return connection.execute(text(
        "DELETE FROM " + table + " t "
        "WHERE NOT EXISTS (SELECT 1 FROM " + stage + " s WHERE " + same_key + ")")).rowcount


def save_commit_marker(connection: Connection, run_id: int, totals: dict) -> None:
    connection.execute(text(
        "UPDATE pipeline_runs SET load_committed_at = CURRENT_TIMESTAMP, "
        "inserted_count = :inserted, updated_count = :updated, unchanged_count = :unchanged, "
        "deleted_count = :deleted WHERE run_id = :run_id"),
        {"inserted": totals["inserted"], "updated": totals["updated"],
         "unchanged": totals["unchanged"], "deleted": totals["deleted"], "run_id": run_id})


def load_all(tables: dict, load_type: str = "INCREMENTAL", run_id: int | None = None) -> dict:
    totals = {"inserted": 0, "updated": 0, "unchanged": 0, "deleted": 0}
    with engine.begin() as connection:
        if load_type == "FULL":
            clear_tables(connection)
        for table, key_columns, columns in TABLES:
            stage_table(connection, table, columns, tables[table])
        if load_type != "FULL":
            for table, key_columns, columns in TABLES:
                check_not_empty(connection, table, len(tables[table]))
            for table, key_columns, columns in reversed(TABLES):
                deleted = delete_missing(connection, table, key_columns)
                logger.info("Deleted from %s: %s", table, deleted)
                totals["deleted"] += deleted
        for table, key_columns, columns in TABLES:
            result = merge_table(connection, table, key_columns, columns, len(tables[table]))
            logger.info("Loaded %s: %s", table, result)
            for name in result:
                totals[name] += result[name]
        if run_id is not None:
            save_commit_marker(connection, run_id, totals)
    return totals