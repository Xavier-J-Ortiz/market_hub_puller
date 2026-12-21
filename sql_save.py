"""
Create SQLite DB and table of regional market orders.

After fetching the data from the web endpoints, this module creates the sql table where all the
market orders for a given region are stored.
"""

import sqlite3

import httpx

from fetch_parse import RegionOrders, parse_region_orders


def create_region_order_sql_table(
    region_orders_responses: list[httpx.Response], region: str, file_location: str
) -> None:
    """Create sql table for each set of regional orders."""
    con = sqlite3.connect(f"{file_location}/region_orders.db")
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
