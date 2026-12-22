"""
Create SQLite DB and table of regional market orders.

After fetching the data from the web endpoints, this module creates the sql table where all the
market orders for a given region are stored.
"""

import sqlite3
from pathlib import Path

import httpx

from fetch_parse import (
    RegionOrders,
    UniverseIdsNamesCategories,
    getNames,
    parse_region_orders,
)


def create_region_order_sql_table(
    region_orders_responses: list[httpx.Response],
    region: str,
    db_path: Path,
) -> None:
    """Create sql table for each set of regional orders."""
    con = sqlite3.connect(db_path)
    region_orders: RegionOrders = parse_region_orders(region_orders_responses)
    region_underscore: str = region.replace(" ", "_")
    cursor = con.execute(
        f"CREATE TABLE IF NOT EXISTS {region_underscore}_orders (duration INTEGER, is_buy_order "
        + "BOOL, issued TEXT, location_id INTEGER, min_volume INTEGER, order_id INTEGER PRIMARY "
        + "KEY, price REAL, range TEXT, system_id INTEGER, type_id INTEGER, volume_remain INTEGER, "
        + "volume_total INTEGER)"
    )
    cursor = con.execute(f"DELETE FROM {region_underscore}_orders")
    try:
        cursor = con.executemany(
            f"INSERT INTO {region_underscore}_orders (duration, is_buy_order, issued, "
            + "location_id, min_volume, order_id, price, range, system_id, type_id, "
            + "volume_remain, volume_total) VALUES (:duration, :is_buy_order, :issued, "
            + ":location_id, :min_volume, :order_id, :price, :range, :system_id, :type_id, "
            + ":volume_remain, :volume_total)",
            [order.model_dump() for order in region_orders],
        )
    except sqlite3.IntegrityError as error:
        print(f"An IntegrityError has occurred: {error}\n")
        print(f"Error code: {error.sqlite_errorcode}\n")
        print(f"Error name: {error.sqlite_errorname}\n")
    cursor.close()
    con.commit()
    con.close()


def get_unique_item_ids(db_path: Path) -> list[int]:
    """Get all unique item ids to fetch names of items."""
    tables_query: str = """
    SELECT name FROM sqlite_master 
    WHERE type = 'table' 
    AND 
    name LIKE '%_orders'
            """
    con: sqlite3.Connection = sqlite3.connect(db_path)
    cursor = con.execute(tables_query)
    tables: list[tuple[str]] = cursor.fetchall()
    # Creating item_names_ids_categories table, as we can't cross check all market order item IDs if
    # the table doesn't exist.
    create_names_database(con)
    subquery: list[str] = [f"SELECT DISTINCT type_id as id FROM {table[0]} " for table in tables]
    items_query: str = "UNION ALL ".join(subquery)
    market_items_union_ids_names_cat = (
        f"{items_query} UNION ALL SELECT id FROM item_names_ids_categories "
        + "EXCEPT SELECT id from item_names_ids_categories"
    )
    try:
        cursor = con.execute(market_items_union_ids_names_cat)
    except sqlite3.OperationalError as error:
        print(f"There is an operationl Error: {error}\n")
        print(f"Error code: {error.sqlite_errorcode}\n")
        print(f"Error name: {error.sqlite_errorname}\n")
    query_result: list[tuple[int]] = cursor.fetchall()
    unique_item_ids: list[int] = [id[0] for id in query_result]
    cursor.close()
    con.close()
    return unique_item_ids


# TODO: create function to create and save the names db into path.
def create_names_database(con: sqlite3.Connection):
    """Create the names database if it doesn't already exist."""
    create_names_table: str = (
        "CREATE TABLE IF NOT EXISTS item_names_ids_categories "
        + "(id INTEGER PRIMARY KEY, name TEXT, category TEXT)"
    )
    try:
        cursor = con.execute(create_names_table)
        cursor.close()
    except sqlite3.IntegrityError as error:
        print(f"An IntegrityError has occurred: {error}\n")
        print(f"Error code: {error.sqlite_errorcode}\n")
        print(f"Error name: {error.sqlite_errorname}\n")
    con.commit()


def add_names_to_database(
    unique_item_ids: list[int],
    db_path: Path,
):
    """Add market order item Names and IDs it's item_names_ids_categories table."""
    # TODO: add a check to verify all items in the database have the same name. Perhaps this should
    #   be done once a day, after downtime, as item names tend to change due to tiericide or
    #   seasonal items expiring.
    con = sqlite3.connect(db_path)
    uincs: UniverseIdsNamesCategories = getNames(unique_item_ids)
    add_names_query: str = (
        "INSERT OR REPLACE INTO item_names_ids_categories (id, name, category) VALUES (:id,"
        + " :name, :category)"
    )
    cursor = con.executemany(add_names_query, [uinc.model_dump() for uinc in uincs])
    cursor.close()
    con.commit()
