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
    UniverseIdsNamesCategories,
    fetch_region_orders,
    getAttempts,
    getNames,
    parse_region_orders,
    region_orders_adapter,
)
from sql_save import add_names_to_database, create_region_order_sql_table, get_unique_item_ids

# TODO: Consolidate and rethink pytest.fixtures, as test complexity has increased
MOCK_PAGE_LENGTH = 2
REGION_ID: int = 10000002


@pytest.fixture
def region_orders_1() -> str:
    """Return Simple example order list."""
    # TODO: add multiple real entries here, Maybe the SoE ships Astero & Stratios.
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
    # TODO: add multiple real entries here, Maybe the SoE ships Nestor & Odysseus.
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
    # TODO: investigate if necessary to have a `mock_header`, or if we can skip.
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
def url_1():
    """Test url_1 fixture."""
    return f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=1"


@pytest.fixture
def url_2():
    """Test url_2 fixture."""
    return f"https://esi.evetech.net/markets/{REGION_ID}/orders?page=2"


@pytest.fixture
def region_order_routes(
    region_orders_1: str,
    region_orders_2: str,
    url_1: str,
    url_2: str,
    mock_header: dict[str, str],
) -> tuple[respx.Route, respx.Route]:
    """Return mocked routes for regional market orders."""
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


# TODO: Think about multi-region tests.


@respx.mock
def test_get_attempts_successful(
    region_orders_1: str,
    url_1: str,
    region_order_routes: tuple[respx.Route, respx.Route],
):
    """Test the getAttempts function on a successful fetch."""
    route_1, _ = region_order_routes
    response_1 = getAttempts(url_1)

    assert route_1.called
    assert region_orders_adapter.validate_json(
        region_orders_1
    ) == region_orders_adapter.validate_json(response_1.text)


@respx.mock
def test_get_attempts_bad_route(url_1: str):
    """Test behavior of that getAttempts on an HTTP 404."""
    route_1 = respx.get(url_1).mock(return_value=httpx.Response(404))
    try:
        _ = getAttempts(url_1)
    except RetryError:
        assert True
    assert route_1.called


@respx.mock
def test_get_attempts_route_bad_then_good(
    region_orders_1: str,
    url_1: str,
    mock_header: dict[str, str],
):
    """Test behavior of that getAttempts on an HTTP 404."""

    def bad_then_good_route(
        _request: httpx.Request,
        route: respx.Route,
    ):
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
    region_order_routes: tuple[respx.Route, respx.Route],
    url_1: str,
):
    """Test creating a SQL table from a RegionOrders object with a single OrderData object."""
    route_1, _ = region_order_routes
    orders_response: list[httpx.Response] = [getAttempts(url_1)]
    db_location = "/tmp/"
    region = "test region"
    db_path: Path = Path(f"{db_location}/region_orders.db")
    create_region_order_sql_table(orders_response, region, db_path)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    cursor = con.execute(
        f"SELECT order_id, price FROM {region.replace(' ', '_')}_orders WHERE order_id = ?", (0,)
    )
    row: sqlite3.Row | None = cast(sqlite3.Row | None, cursor.fetchone())
    price_check = 10.34
    assert route_1.called
    assert exists(db_path)
    assert db_path.stat().st_size > 0
    assert row is not None
    assert row["order_id"] == 0
    assert row["price"] == price_check
    db_path.unlink()


@respx.mock
def test_create_region_order_sql_table_multiple_orders(
    region_order_routes: tuple[respx.Route, respx.Route],
    url_1: str,
    url_2: str,
):
    """Test creating a SQL table from a RegionOrders object with two OrderData objects."""
    route_1, route_2 = region_order_routes
    orders_response: list[httpx.Response] = [getAttempts(url_1)] + [getAttempts(url_2)]
    db_location = "/tmp/"
    region = "test region"
    db_path: Path = Path(f"{db_location}/region_orders.db")
    create_region_order_sql_table(orders_response, region, db_path)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    cursor = con.execute(
        f"SELECT order_id, price FROM {region.replace(' ', '_')}_orders WHERE order_id >= ?", (0,)
    )
    rows = cursor.fetchall()
    cursor.close()
    rows_len: int = 2
    price_check_1 = 10.34
    price_check_2 = 10.35
    assert route_1.called
    assert route_2.called
    assert exists(db_path)
    assert db_path.stat().st_size > 0
    assert rows is not None
    assert len(rows) == rows_len
    assert rows[0]["order_id"] == 0
    assert rows[1]["order_id"] == 1
    assert rows[0]["price"] == price_check_1
    assert rows[1]["price"] == price_check_2
    db_path.unlink()
    # TODO: Add IntegrityError tests for create_region_order_sql_table.
    # TODO: Add HTTPStatusError tests for getAttempts.
    # TODO: Add ReadTimeout tests for getAttempts.


@pytest.fixture
@respx.mock
def two_item_db(
    region_order_routes: tuple[respx.Route, respx.Route],
    url_1: str,
    url_2: str,
) -> tuple[str, Path]:
    """Create a database of two items."""
    db_location: str = "/tmp/"
    db_path: Path = Path(f"{db_location}region_orders.db")
    if db_path.exists():
        db_path.unlink()
    _route_1, _route_2 = region_order_routes
    orders_response: list[httpx.Response] = [getAttempts(url_1)] + [getAttempts(url_2)]
    region = "test region"
    create_region_order_sql_table(orders_response, region, db_path)
    return db_location, db_path


@pytest.fixture
def item_ids() -> list[int]:
    """List of item IDs."""
    return [
        33468,
        33470,
        33472,
        89607,
    ]


@pytest.fixture
def item_names() -> list[str]:
    """List of item names."""
    return [
        "Astero",
        "Stratios",
        "Nestor",
        "Odysseus",
    ]


@pytest.fixture
def item_names_json() -> str:
    """JSON return of item IDs when using `Bulk names to IDs` ESI end point.

    https://developers.eveonline.com/api-explorer#/operations/PostUniverse
    """
    return """
        [
          {
            "category": "inventory_type",
            "id": 33468,
            "name": "Astero"
          },
          {
            "category": "inventory_type",
            "id": 33470,
            "name": "Stratios"
          },
          {
            "category": "inventory_type",
            "id": 33472,
            "name": "Nestor"
          },
          {
            "category": "inventory_type",
            "id": 89607,
            "name": "Odysseus"
          }
        ]
           """


@respx.mock
def test_get_names_from_ids(item_ids: list[int], item_names: list[str], item_names_json: str):
    """Test fetching names of all items on order."""
    url_post = "https://esi.evetech.net/universe/names"
    _route_post = respx.post(url_post).mock(
        return_value=httpx.Response(200, content=item_names_json.encode("UTF-8"))
    )
    ids_names_categories: UniverseIdsNamesCategories = getNames(item_ids)
    names = [idc.name for idc in ids_names_categories]
    ids = [idc.id for idc in ids_names_categories]
    assert set(names) == set(item_names)
    assert set(ids) == set(item_ids)
    assert all(isinstance(name, str) for name in names)
    assert all(isinstance(id, int) for id in ids)


@respx.mock
def test_get_item_ids_from_database(two_item_db: tuple[str, Path], item_names_json: str):
    """Test getting item IDs (type_id) from database."""
    url_post = "https://esi.evetech.net/universe/names"
    _route_post = respx.post(url_post).mock(
        return_value=httpx.Response(200, content=item_names_json.encode("UTF-8"))
    )
    _db_location, db_path = two_item_db
    assert Path.exists(db_path)
    unique_item_ids: list[int] = get_unique_item_ids(db_path)
    add_names_to_database(unique_item_ids, db_path)
    assert set(unique_item_ids) == set([0, 1])
    db_path.unlink()


def test_get_item_ids_from_multiple_tables():
    # TODO: implement test for multiple tables.
    """TBD."""
    pass


def test_save_item_universe_name_id_data(item_names_json):
    """TBD."""
    # TODO: create test for the id_name_category table successfully saved.
    pass


# TODO: Create test that only adds new items into `id_name_category`
# TODO: Create test that updates names of all entries in `id_name_category`
