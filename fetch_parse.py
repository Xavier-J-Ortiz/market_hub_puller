"""Fetch and parse JSON data from the Eve ESI API.

This module targets specific endpoints to retrieve data for the application.
"""

import json

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

MAX_RETRIES = 3


class RetryError(Exception):
    """Raised when an operation has exceeded it's retry limit."""


class OrderData(BaseModel):
    """represent an order within the array that is returned from a successful https://developers.eveonline.com/api-explorer#/operations/PostUniverseIds."""

    duration: int
    is_buy_order: bool
    issued: str
    location_id: int
    min_volume: int
    order_id: int
    price: float
    range: str
    system_id: int
    type_id: int
    volume_remain: int
    volume_total: int


"""RegionOrders represents what is returned from https://developers.eveonline.com/api-explorer#/operations/PostUniverseIds."""
type RegionOrders = list[OrderData]
region_orders_adapter = TypeAdapter(RegionOrders)


def fetch_region_orders(market_id: int) -> list[httpx.Response]:
    """Fetch json string from the regional market API."""
    region_orders_responses: list[httpx.Response] = []
    page = 1
    url = f"https://esi.evetech.net/markets/{market_id}/orders?page={page}"
    response: httpx.Response = getAttempts(url)
    pages = int(response.headers["x-pages"])
    region_orders_responses.append(response)
    for page in range(2, pages + 1):
        url = f"https://esi.evetech.net/markets/{market_id}/orders?page={page}"
        response = getAttempts(url)
        region_orders_responses.append(response)
    return region_orders_responses


def getAttempts(url: str) -> httpx.Response:
    """Attempt and retries to fetch url data."""
    retries: int = MAX_RETRIES
    while retries != 0:
        try:
            request: httpx.Response = httpx.get(url)
            _ = request.raise_for_status()
            if retries != MAX_RETRIES:
                print(f"Retry {3 - retries} was successful.\n")
            return request
        except httpx.HTTPStatusError as error:
            retries -= 1
            print(
                f"An http {error.response.status_code} error occurred on url: {error}\n on url "
                + f"{error.request.url}.\n"
                + f"These are the response headers: {error.response.headers}.\n"
                + f"There are {retries} retries left.\n"
            )
        except httpx.ReadTimeout as error:
            retries -= 1
            print(
                f"A RetryTimeout has occurred while attempting to reach {error.request.url}.\n. "
                + f"There are {retries} retries left."
            )
    raise RetryError(f"Retries exceeded while attempting to reach {url}.")


def parse_region_orders(
    region_orders_responses: list[httpx.Response],
) -> RegionOrders:
    """Parse json string from fetch_region_orders()."""
    answer: RegionOrders = []
    try:
        for order in region_orders_responses:
            answer = answer + region_orders_adapter.validate_json(order.text)
    except ValidationError as e:
        print("Invalid data received:", e.json())
    return answer


class UniverseIdNameCategory(BaseModel):
    """A row of `Get names and categories for a set of IDs` https://developers.eveonline.com/api-explorer#/operations/PostUniverseNames."""

    id: int
    name: str
    category: str


type UniverseIdsNamesCategories = list[UniverseIdNameCategory]
uincs_adapter = TypeAdapter(UniverseIdsNamesCategories)


def getNames(item_ids: list[int]) -> UniverseIdsNamesCategories:
    """Get names for every item within a list of strings."""
    # TODO: should we save these in a db as well? should we save it as the end point's full output
    # for `get names and categories for a set of IDs`? or should we save it as just `name` and
    # `type_id`?
    MAX_CHUNK_LENGTH = 1000
    url_post = "https://esi.evetech.net/universe/names"
    chunk: list[int] = []
    chunks_item_ids: list[list[int]] = []
    for id in item_ids:
        if len(chunk) == MAX_CHUNK_LENGTH:
            chunks_item_ids.append(chunk)
            chunk = []
            chunk.append(id)
        else:
            chunk.append(id)
    if len(chunk) != 0:
        chunks_item_ids.append(chunk)
    names: UniverseIdsNamesCategories = []
    retries: int = 3
    for chunk in chunks_item_ids:
        try:
            request: httpx.Response = httpx.post(
                url_post, headers={"Content-Type": "application/json"}, content=json.dumps(chunk)
            )
            _ = request.raise_for_status()
            if retries != MAX_RETRIES:
                print(f"Retry {3 - retries} was successful.\n")
            names = names + uincs_adapter.validate_json(request.text)
        except httpx.HTTPStatusError as error:
            retries -= 1
            print(
                f"An http status {error.response.status_code} error occurred on url: {error}\n "
                + f"on url {error.request.url}.\n"
                + f"These are the response headers: {error.response.headers}.\n"
                + f"There are {retries} retries left.\n"
            )
        except httpx.HTTPError as error:
            retries -= 1
            print(
                f"A general http error has occurred: {error}"
                + f"There are {retries} retries left.\n"
            )
        if retries == 0:
            raise RetryError(f"Retries exceeded while attempting to reach {url_post}.")
    return names
