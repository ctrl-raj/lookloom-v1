"""Find Indian shopping results for an identified garment."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from pydantic import BaseModel

from lookloom.schemas import ClothingItem


MAX_PRODUCTS = 5
RESTRICTOR = (
    "error,shopping_results[0:5].{title,source,price,product_link,thumbnail},"
    "inline_shopping_results[0:5].{title,source,price,link,thumbnail}"
)


class Product(BaseModel):
    title: str
    source: str | None = None
    price: str | None = None
    url: str | None = None
    thumbnail: str | None = None


class ShoppingError(Exception):
    """A product search failed; never expose upstream URLs containing the API key."""


def make_query(item: ClothingItem) -> str:
    # The description contains useful fit details; category/color help short descriptions.
    return " ".join(part.strip() for part in (item.category, item.color, item.pattern, item.description) if part and part.strip())


def search_products(query: str) -> list[Product]:
    params = urlencode({
        "engine": "google_shopping",
        "q": query,
        "gl": "in",
        "hl": "en",
        "json_restrictor": RESTRICTOR,
        "api_key": os.environ["SERPAPI_API_KEY"],
    })
    try:
        with urlopen(f"https://serpapi.com/search?{params}", timeout=15) as response:
            payload = json.load(response)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        raise ShoppingError("Shopping search failed") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise ShoppingError("Shopping search failed")
    products = []
    for group in ("shopping_results", "inline_shopping_results"):
        results = payload.get(group, [])
        if not isinstance(results, list):
            raise ShoppingError("Unexpected shopping response")
        for result in results:
            if not isinstance(result, dict) or not isinstance(result.get("title"), str):
                continue
            def optional_text(value):
                return value if isinstance(value, str) else None
            products.append(Product(
                title=result["title"],
                source=optional_text(result.get("source")),
                price=optional_text(result.get("price")),
                url=optional_text(result.get("product_link") or result.get("link")),
                thumbnail=optional_text(result.get("thumbnail")),
            ))
            if len(products) == MAX_PRODUCTS:
                return products
    return products
