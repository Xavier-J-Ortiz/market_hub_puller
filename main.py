"""Pull Market Hub Data for market arbitrage usage."""

from pathlib import Path

from fetch_parse import fetch_region_orders
from sql_save import add_names_to_database, create_region_order_sql_table, get_unique_item_ids

MARKETS = {
    "The Forge": 10000002,
    "Domain": 10000043,
    "Heimatar": 10000030,
    "Sinq Laison": 10000032,
    "Metropolis": 10000042,
}


def main():
    """Fetch regional market orders and screen for arbitrage opportunities."""
    db_location: str = "./saved_data/"
    db_file_name: str = "region_orders.db"
    Path(db_location).mkdir(exist_ok=True)
    db_path: Path = Path(f"{db_location}{db_file_name}")
    for market_name, market_id in MARKETS.items():
        region_order_responses = fetch_region_orders(market_id)
        print(
            f"{market_name} orders have been downloaded from the interwebs."
            + " Inserting into to region order database next."
        )
        create_region_order_sql_table(region_order_responses, market_name, db_path)
        print(f"{market_name} orders table have inserted into the region orders database.")
    unique_item_ids = get_unique_item_ids(db_path)
    add_names_to_database(unique_item_ids, db_path)


if __name__ == "__main__":
    main()
