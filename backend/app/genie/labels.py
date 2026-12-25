"""Says what Genie is doing in plain words, from the tool it called and what came back."""

from collections.abc import Mapping
from typing import Any

_RUNNING = {
    "get_menu": "Reading the menu",
    "add_to_cart": "Adding to your cart",
    "update_cart_item": "Changing your cart",
    "view_cart": "Checking your cart",
    "set_budget": "Setting your budget",
    "preview_order": "Working out the bill",
    "place_order": "Placing your order",
    "track_order": "Checking your order",
    "list_orders": "Looking at your past orders",
    "cancel_order": "Cancelling your order",
    "show_options": "Picking the best options",
    "note_diet_or_allergy": "Noting what you can't have",
    "end_conversation": "Saying goodbye",
}
_FAILED = {
    "search_restaurants": "Couldn't search for that",
    "get_menu": "Couldn't open that menu",
    "add_to_cart": "Couldn't add that",
    "update_cart_item": "Couldn't change your cart",
    "preview_order": "Couldn't make a bill",
    "place_order": "Not ordered yet",
    "cancel_order": "Couldn't cancel the order",
}


def running_label(tool: str, args: Mapping[str, Any]) -> str:
    if tool != "search_restaurants":
        return _RUNNING.get(tool, "Working on it")
    words = []
    spice = args.get("min_spice")
    if isinstance(spice, int) and spice >= 3:  # nothing has checked the arguments yet
        words.append("spicy")
    if args.get("jain_only"):
        words.append("Jain")
    elif args.get("veg_only"):
        words.append("veg")
    words.append(args.get("dish") or args.get("query") or args.get("cuisine") or "food")
    label = "Searching for " + " ".join(str(word) for word in words)
    if args.get("max_total"):
        label += f" under ₹{args['max_total']}"
    return label


def failed_label(tool: str) -> str:
    return _FAILED.get(tool, "That didn't work")


def done_label(tool: str, args: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    match tool:
        case "search_restaurants":
            count = sum(len(found["dishes"]) for found in result["results"])
            if count:
                return f"Found {_count(count, 'dish', 'dishes')}"
            others = sum(len(found["dishes"]) for found in result["alternatives"])
            return f"No exact match, but found {others} more to try" if others else "Found no match"
        case "get_menu":
            return f"Read the menu of {result['restaurant']['name']}"
        case "add_to_cart":
            return f"Added {_name_in(result, args) or 'it'} to your cart"
        case "update_cart_item":
            name = _name_in(result, args)
            return f"Changed {name} to {args['quantity']}" if name else "Removed it from your cart"
        case "view_cart":
            return "Checked your cart"
        case "set_budget" if result.get("raised_from"):
            return f"Raised the budget from ₹{result['raised_from']:,} to ₹{result['budget']:,}"
        case "set_budget":
            return f"Set the budget to ₹{result['budget']:,}"
        case "preview_order":
            return f"Made the bill for {result['restaurant']}"
        case "place_order":
            return "Order placed"
        case "track_order":
            return "Checked your order"
        case "list_orders":
            return "Looked at your past orders"
        case "cancel_order":
            return "Order cancelled"
        case "show_options":
            return f"Picked {_count(len(result['shown']), 'option', 'options')}"
        case "note_diet_or_allergy":
            return "Noted what you can't have"
        case "end_conversation":
            return "Said goodbye"
        case _:
            return "Done"


def _name_in(cart: Mapping[str, Any], args: Mapping[str, Any]) -> str | None:
    return next((i["name"] for i in cart["items"] if i["dish_id"] == args["dish_id"]), None)


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"
