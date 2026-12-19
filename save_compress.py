"""
Save and load regional order data to and from a compressed zstd file.

Allows saving to a zstd file for later lookup, as well as sharing with other tools or for a later
quick lookup instead of re-fetching the data.
"""

from compression import zstd
from pathlib import Path

from fetch_parse import RegionOrders, region_orders_adapter


def save_region_orders(region_orders: RegionOrders, file_path: Path) -> None:
    """Save regional orders into a file specified in `file_path`."""
    with zstd.open(file_path, mode="wb", level=3) as z:
        _ = z.write(region_orders_adapter.dump_json(region_orders, indent=2))


def load_region_orders(file_path: Path) -> RegionOrders:
    """Load regional orders from a file specified in `file_path`."""
    with zstd.open(file_path, mode="rb") as z:
        loaded_data = region_orders_adapter.validate_json(z.read())
        return loaded_data
