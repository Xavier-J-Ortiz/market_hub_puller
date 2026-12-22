"""Tests fetch_parse module."""

import gzip
import sqlite3
from ntpath import exists
from pathlib import Path
from typing import cast

import httpx
import pytest
import respx

from fetch_parse import (
    RegionOrders,
    RetryError,
    fetch_region_orders,
    getAttempts,
    parse_region_orders,
    region_orders_adapter,
)
from sql_save import create_region_order_sql_table

MOCK_PAGE_LENGTH = 2
REGION_ID: int = 10000002


@pytest.fixture
def region_orders_1() -> str:
    """Return Simple example order list."""
    return """
        [
          {
            "duration": 0,
            "is_buy_order": true,
            "issued": "2019-08-24T14:15:22Z",
            "location_id": 0,
            "min_volume": 0,
            "order_id": 0,
            "price": 10.34,
            "range": "station",
            "system_id": 0,
            "type_id": 0,
            "volume_remain": 0,
            "volume_total": 0
          }
        ]
    """


@pytest.fixture
def region_orders_2() -> str:
    """Return Simple example order list."""
    return """
        [
          {
            "duration": 0,
            "is_buy_order": true,
            "issued": "2019-08-24T14:15:22Z",
            "location_id": 0,
            "min_volume": 0,
            "order_id": 1,
            "price": 10.35,
            "range": "station",
            "system_id": 1,
            "type_id": 1,
            "volume_remain": 1,
            "volume_total": 0
          }
        ]
    """


@pytest.fixture
def mock_header() -> dict[str, str]:
    """Mock Header for mock responses."""
    return {
        "date": "Sat, 10 Oct 2026 14:43:15 GMT",
        "content-type": "application/json; charset=UTF-8",
        "transfer-encoding": "chunked",
        "connection": "keep-alive",
        "access-control-allow-origin": "*",
        "access-control-expose-headers": "\
                Etag, \
                Retry-After, \
                X-Compatibility-Date, \
                X-Esi-Error-Limit-Remain, \
                X-Esi-Error-Limit-Reset, \
                X-Pages, \
                X-Ratelimit-Group, \
                X-Ratelimit-Limit, \
                X-Ratelimit-Remaining, \
                X-Ratelimit-Used\
                ",
        "cache-control": "public",
        "content-encoding": "gzip",
        "content-language": "en",
        "etag": '"3e7737d589195b9c3b34265d43ea9a345b107228cead2722fde330e1"',
        "expires": "Sat, 10 Oct 2026 14:45:36 GMT",
        "last-modified": "Sat, 10 Oct 2026 14:40:36 GMT",
        "strict-transport-security": "max-age=31536000",
        "vary": "X-Tenant, Accept-Language, X-Compatibility-Date, Accept-Encoding",
        "x-compatibility-date": "2020-01-01",
        "x-esi-cache-status": "HIT",
        "x-esi-request-id": "f3ea6f8d-169b-4841-b81b-d4b0fe83ede5",
        "x-pages": "2",
        "x-ratelimit-group": "market-order",
        "x-ratelimit-limit": "12000/15m",
        "x-ratelimit-remaining": "11995",
        "x-ratelimit-used": "2",
    }


@pytest.fixture
def region_order_routes(
    region_orders_1: str,
    region_orders_2: str,
    mock_header: dict[str, str],
) -> tuple[respx.Route, respx.Route]:
    """Return mocked routes for regional market orders."""
    url_1 = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"
    url_2 = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=2"

    route_1 = respx.get(url_1).mock(
        return_value=httpx.Response(
            200,
            headers=mock_header,
            content=gzip.compress(region_orders_1.encode("UTF-8")),
        )
    )
    route_2 = respx.get(url_2).mock(
        return_value=httpx.Response(
            200,
            headers=mock_header,
            content=gzip.compress(region_orders_2.encode("UTF-8")),
        )
    )
    return route_1, route_2


@respx.mock
def test_fetch_region_order_data(
    region_orders_1: str,
    region_orders_2: str,
    region_order_routes: tuple[respx.Route, respx.Route],
):
    """Test fetch_region_orders()."""
    route_1, route_2 = region_order_routes

    results = fetch_region_orders(REGION_ID)
    assert len(results) == MOCK_PAGE_LENGTH

    # page 1 results
    assert results[0].text == region_orders_1
    assert results[0].headers["x-pages"] == "2"
    assert route_1.called

    # page 2 results
    assert results[1].text == region_orders_2
    assert results[1].headers["x-pages"] == "2"
    assert route_2.called


@respx.mock
def test_parse_region_order_data(
    region_orders_1: str,
    region_orders_2: str,
    region_order_routes: tuple[respx.Route, respx.Route],
):
    """Test parse_region_orders()."""
    route_1, route_2 = region_order_routes
    result = parse_region_orders(fetch_region_orders(REGION_ID))
    region_orders: RegionOrders = region_orders_adapter.validate_json(
        region_orders_1
    ) + region_orders_adapter.validate_json(region_orders_2)
    assert route_1.called
    assert route_2.called
    assert result == region_orders


@respx.mock
def test_get_attempts_successful(
    region_orders_1: str,
    region_order_routes: tuple[respx.Route, respx.Route],
):
    """Test the getAttempts function on a successful fetch."""
    url_1: str = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"
    route_1 = region_order_routes[0]
    response_1 = getAttempts(url_1)

    assert route_1.called
    assert region_orders_adapter.validate_json(
        region_orders_1
    ) == region_orders_adapter.validate_json(response_1.text)


@respx.mock
def test_get_attempts_bad_route():
    """Test behavior of that getAttempts on an HTTP 404."""
    url_1: str = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"
    route_1 = respx.get(url_1).mock(return_value=httpx.Response(404))
    try:
        _ = getAttempts(url_1)
    except RetryError:
        assert True
    assert route_1.called


@respx.mock
def test_get_attempts_route_bad_then_good(mock_header: dict[str, str], region_orders_1: str):
    """Test behavior of that getAttempts on an HTTP 404."""

    def bad_then_good_route(_request: httpx.Request, route: respx.Route):
        """Create the behavior of returning a 404 on first try, then a good response on retries."""
        if route.call_count == 0:
            return httpx.Response(404)
        else:
            return httpx.Response(
                200,
                headers=mock_header,
                content=gzip.compress(region_orders_1.encode("UTF-8")),
            )

    # Static successful try value
    successful_try = 2
    url_1: str = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"
    route_1 = respx.get(url_1).mock(side_effect=bad_then_good_route)
    try:
        response = getAttempts(url_1)
    except RetryError:
        assert False
    assert route_1.called
    assert route_1.call_count == successful_try
    assert region_orders_adapter.validate_json(
        response.text
    ) == region_orders_adapter.validate_json(region_orders_1)


@respx.mock
def test_create_region_order_sql_table_single_order(
    mock_header: dict[str, str], region_orders_1: str
):
    """Test creating a SQL table from a RegionOrders object with a single OrderData object."""
    url_1: str = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"
    route_1 = respx.get(url_1).mock(
        return_value=httpx.Response(
            200,
            headers=mock_header,
            content=gzip.compress(region_orders_1.encode("UTF-8")),
        )
    )
    orders_response: list[httpx.Response] = [getAttempts(url_1)]
    file_location = "/tmp/"
    region = "test region"
    file_path: Path = Path(f"{file_location}/region_orders.db")
    create_region_order_sql_table(orders_response, region, file_location)
    con = sqlite3.connect(file_path)
    con.row_factory = sqlite3.Row
    cursor = con.execute(
        f"SELECT order_id, price FROM {region.replace(' ', '_')}_orders WHERE order_id = ?", (0,)
    )
    row: sqlite3.Row | None = cast(sqlite3.Row | None, cursor.fetchone())
    price_check = 10.34
    assert route_1.called
    assert exists(file_path)
    assert file_path.stat().st_size > 0
    assert row is not None
    assert row["order_id"] == 0
    assert row["price"] == price_check
    file_path.unlink()


@respx.mock
def test_create_region_order_sql_table_multiple_orders(
    mock_header: dict[str, str], region_orders_1: str, region_orders_2: str
):
    """Test creating a SQL table from a RegionOrders object with two OrderData objects."""
    url_1: str = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"
    route_1 = respx.get(url_1).mock(
        return_value=httpx.Response(
            200,
            headers=mock_header,
            content=gzip.compress(region_orders_1.encode("UTF-8")),
        )
    )
    url_2 = f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=2"
    route_2 = respx.get(url_2).mock(
        return_value=httpx.Response(
            200,
            headers=mock_header,
            content=gzip.compress(region_orders_2.encode("UTF-8")),
        )
    )
    orders_response: list[httpx.Response] = [getAttempts(url_1)] + [getAttempts(url_2)]
    file_location = "/tmp/"
    region = "test region"
    file_path: Path = Path(f"{file_location}/region_orders.db")
    create_region_order_sql_table(orders_response, region, file_location)
    con = sqlite3.connect(file_path)
    con.row_factory = sqlite3.Row
    cursor = con.execute(
        f"SELECT order_id, price FROM {region.replace(' ', '_')}_orders WHERE order_id >= ?", (0,)
    )
    rows = cursor.fetchall()
    cursor.close()
    rows_len: int = 2
    price_check_1 = 10.34
    price_check_2 = 10.35
    print(rows)
    assert route_1.called
    assert route_2.called
    assert exists(file_path)
    assert file_path.stat().st_size > 0
    assert rows is not None
    assert len(rows) == rows_len
    assert rows[0]["order_id"] == 0
    assert rows[1]["order_id"] == 1
    assert rows[0]["price"] == price_check_1
    assert rows[1]["price"] == price_check_2
    file_path.unlink()
    # TODO: Add IntegrityError tests for create_region_order_sql_table.
    # TODO: Add HTTPStatusError tests for getAttempts.
    # TODO: Add ReadTimeout tests for getAttempts.
