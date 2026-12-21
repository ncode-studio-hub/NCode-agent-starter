"""The three tools the agent can call, and the schemas the model sees."""
import json
from pathlib import Path

CATALOG = Path(__file__).with_name("catalog.json")


class ToolError(Exception):
    """A tool failed. The loop turns this into an error result for the model."""


def _items():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def search_catalog(query):
    words = query.lower().split()
    if not words:
        raise ToolError("search_catalog needs a query")
    hits = [i for i in _items() if all(w in f"{i['name']} {i['specs']}".lower() for w in words)]
    if not hits:
        raise ToolError(f"no laptop matched {query!r}: search matches words in the name and specs, not prices")
    return {"results": [{"sku": i["sku"], "name": i["name"], "price": i["price"]} for i in hits]}


def get_item(sku):
    for item in _items():
        if item["sku"].lower() == sku.lower():
            return item
    raise ToolError(f"no item with sku {sku!r}")


def delete_item(sku):
    items = _items()
    left = [i for i in items if i["sku"].lower() != sku.lower()]
    if len(left) == len(items):
        raise ToolError(f"no item with sku {sku!r}")
    CATALOG.write_text(json.dumps(left, indent=2) + "\n", encoding="utf-8")
    return {"deleted": sku, "items_left": len(left)}


TOOLS = {"search_catalog": search_catalog, "get_item": get_item, "delete_item": delete_item}

SCHEMAS = [
    {"name": "search_catalog",
     "description": "Search the laptop catalog by words found in the name or specs.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "get_item",
     "description": "Get one laptop by its exact sku, with full specs.",
     "parameters": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]}},
    {"name": "delete_item",
     "description": "Delete a laptop from the catalog. Destructive, needs approval.",
     "parameters": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]}},
]
