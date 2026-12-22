"""Pull Market Hub Data for market arbitrage usage."""

from pathlib import Path

from fetch_parse import fetch_region_orders
from sql_save import create_region_order_sql_table

MARKETS = {
    "The Forge": 10000002,
    "Domain": 10000043,
    "Heimatar": 10000030,
    "Sinq Laison": 10000032,
    "Metropolis": 10000042,
}


def main():
    """Fetch regional market orders and screen for arbitrage opportunities."""
    file_location = "./saved_data/"
    Path(file_location).mkdir(exist_ok=True)
    for market, id in MARKETS.items():
        region_order_responses = fetch_region_orders(id)
        print(
            f"{market} orders have been downloaded from the interwebs."
            + " Inserting into to region order database next."
        )
        create_region_order_sql_table(region_order_responses, market, file_location)
        print(f"{market} orders table have inserted into the region orders database.")


if __name__ == "__main__":
    main()
