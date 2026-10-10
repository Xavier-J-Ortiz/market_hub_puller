"""Pull Market Hub Data for market arbitrage usage."""

from pathlib import Path

from fetch_parse import fetch_region_orders, parse_region_orders
from save_compress import save_region_orders

MARKETS = {
    # "The Forge": 10000002,
    # "Domain": 10000043,
    # "Heimatar": 10000030,
    "Sinq Laison": 10000032,
    "Metropoiis": 10000042,
}


def main():
    """Fetch regional market orders and screen for arbitrage opportunities."""
    file_location = "./saved_data/"
    Path(file_location).mkdir(exist_ok=True)
    for market, id in MARKETS.items():
        region_order_response = fetch_region_orders(id)
        region_orders = parse_region_orders(region_order_response)
        file_name = f"{market}_region_orders.zst"
        file_path = Path(file_location + file_name)
        save_region_orders(region_orders, file_path)
        print(f"{market} region orders saved at {file_path}")
        print(
            f"Fetched all {market} market orders. There are {len(region_orders)}, which is of type "
            + f"{type(region_orders)}, and it's first element is of type {type(region_orders[0])}."
        )


if __name__ == "__main__":
    main()
