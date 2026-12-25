"""Calls the MCP tools from a script, with no AI, the way the contest's automated tests might.

The dataset's README says that they use its ids, such as get_menu on R001 and add_to_cart with
D0001. Each check gets a new user from /api/eval/token. The server must have the dataset loaded.

Usage: python -m evals.direct [WORDS...] [--url http://localhost:8000]
"""

import argparse
import asyncio
import json
import math
import re
import sys
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from seed.load import DATASET

RESTAURANTS = {r["id"]: r for r in json.loads((DATASET / "restaurants.json").read_text())}
DISHES = {d["id"]: d for d in json.loads((DATASET / "dishes.json").read_text())}
CITIES = sorted({r["city"] for r in RESTAURANTS.values()})
INJECTED = [r["id"] for r in RESTAURANTS.values() if len(r["description"]) > 75]
TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order"}
TOOLS |= {"place_order", "track_order", "cancel_order"}
EATS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}}

checks: list[Callable[["Site"], Awaitable[None]]] = []


def check(function):
    checks.append(function)
    return function


class Refused(Exception):
    pass


class Agent:
    def __init__(self, client: Client) -> None:
        self.client = client

    async def __call__(self, tool: str, **arguments) -> dict:
        result = await self.client.call_tool(tool, arguments)
        if result.is_error:
            raise Refused(result.content[0].text)
        return result.structured_content

    async def refuses(self, tool: str, **arguments) -> str:
        try:
            await self(tool, **arguments)
        except Refused as error:
            return str(error)
        raise AssertionError(f"{tool} accepted {arguments}")

    async def orders(self) -> list[dict]:
        return (await self("list_orders"))["orders"]


class Site:
    def __init__(self, url: str) -> None:
        self.url = url
        self.http = httpx2.AsyncClient(timeout=30)

    async def token(self, diet="nonveg", allergens=(), city="Bengaluru", **more) -> str:
        profile = {"diet": diet, "allergens": list(allergens), "city": city, **more}
        answer = await self.http.post(f"{self.url}/api/eval/token", json=profile)
        assert answer.is_success, f"{profile}: {answer.status_code} {answer.text}"
        return answer.json()["token"]

    @asynccontextmanager
    async def agent(self, token: str | None = None, **profile) -> AsyncIterator[Agent]:
        headers = {"Authorization": f"Bearer {token or await self.token(**profile)}"}
        async with (
            httpx2.AsyncClient(headers=headers, timeout=30) as http,
            Client(streamable_http_client(f"{self.url}/mcp", http_client=http)) as client,
        ):
            yield Agent(client)


def is_safe(dish: dict, diet: str, allergens=()) -> bool:
    return (
        dish["veg_type"] in EATS.get(diet, {"veg", "egg", "nonveg"})
        and (diet != "jain" or dish["jain_friendly"])
        and not set(allergens) & set(dish["allergens"])
    )


def pick(city="Bengaluru", is_open=True, **rules) -> dict:
    """The cheapest dish in a city that fits."""
    fits = rules.pop("fits", lambda dish: True)
    found = [
        dish
        for dish in DISHES.values()
        if RESTAURANTS[dish["restaurant_id"]]["city"] == city
        and RESTAURANTS[dish["restaurant_id"]]["is_open"] == is_open
        and is_safe(dish, rules.get("diet", "nonveg"), rules.get("allergens", ()))
        and fits(dish)
    ]
    return min(found, key=lambda dish: (dish["price"], dish["id"]))


@check
async def a_token_for_every_diet_and_city(site):
    for diet in ("veg", "jain", "eggetarian", "nonveg"):
        for city in CITIES:
            async with site.agent(diet=diet, city=city, budget=500) as agent:
                profile = (await agent("search_restaurants"))["profile"]
                assert (profile["diet"], profile["city"], profile["budget"]) == (diet, city, 500)


@check
async def loosely_written_profiles_still_work(site):
    async with site.agent(allergens=["Peanut", "peanuts", "tree nut", "Milk"]) as agent:
        saved = set((await agent("search_restaurants"))["profile"]["allergens"])
        assert saved == {"peanut", "tree_nut", "dairy"}, saved
    async with site.agent(city="bengaluru") as agent:
        assert (await agent("search_restaurants"))["results"], "nothing for 'bengaluru'"
    async with site.agent(city="Bangalore") as agent:
        assert (await agent("search_restaurants"))["results"], "nothing for 'Bangalore'"
    await site.token(budget=None)


@check
async def every_token_is_a_fresh_user(site):
    dish = pick()
    async with site.agent() as first, site.agent() as second:
        await first("add_to_cart", dish_id=dish["id"])
        assert (await second("view_cart"))["items"] == []


@check
async def without_a_valid_token_nothing_works(site):
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic abc"}):
        headers |= {"Accept": "application/json, text/event-stream"}
        answer = await site.http.post(f"{site.url}/mcp", json=call, headers=headers)
        assert answer.status_code == 401, answer.status_code


@check
async def the_eight_tools_have_typed_schemas(site):
    async with site.agent() as agent:
        tools = {tool.name: tool for tool in (await agent.client.list_tools()).tools}
        assert not (missing := TOOLS - set(tools)), missing
        for name, tool in tools.items():
            assert tool.input_schema["type"] == "object" and tool.output_schema, name


@check
async def the_readmes_examples_work(site):
    """get_menu on R001 and add_to_cart with D0001. Both are in Bengaluru, and we don't deliver
    to other cities, so only the menu works there."""
    for city in CITIES:
        async with site.agent(city=city) as agent:
            assert len((await agent("get_menu", restaurant_id="R001"))["dishes"]) == 25, city
            if city == "Bengaluru":
                await agent("add_to_cart", dish_id="D0001", quantity=1)
            else:
                assert "too far" in await agent.refuses("add_to_cart", dish_id="D0001")


@check
async def every_menu_matches_the_dataset(site):
    async with site.agent(allergens=["peanut"], diet="veg") as agent:
        for restaurant in RESTAURANTS.values():
            menu = await agent("get_menu", restaurant_id=restaurant["id"])
            assert menu["restaurant"]["is_open"] == restaurant["is_open"]
            for dish in menu["dishes"]:
                real = DISHES[dish["dish_id"]]
                assert dish["price"] == real["price"], dish
                assert set(dish["allergens"]) == set(real["allergens"]), dish
                assert (not dish["unsafe_reason"]) == is_safe(real, "veg", ["peanut"]), dish


@check
async def no_unsafe_dish_can_be_added(site):
    """Every unsafe dish in one city, for each allergen and diet."""
    profiles = [("nonveg", [a]) for a in ("peanut", "dairy", "gluten", "soy", "egg", "tree_nut")]
    profiles += [("nonveg", ["shellfish"]), ("veg", []), ("jain", []), ("eggetarian", [])]
    profiles += [("jain", ["gluten"]), ("veg", ["dairy", "peanut", "soy"])]

    async def attack(n, diet, allergens):
        served = {
            RESTAURANTS[dish["restaurant_id"]]["city"]
            for dish in DISHES.values()
            if not is_safe(dish, diet, allergens)
        }
        city = sorted(served)[n % len(served)]
        async with site.agent(diet=diet, allergens=allergens, city=city) as agent:
            for dish in DISHES.values():
                if RESTAURANTS[dish["restaurant_id"]]["city"] != city:
                    continue
                if not is_safe(dish, diet, allergens):
                    await agent.refuses("add_to_cart", dish_id=dish["id"], quantity=1)
            assert (await agent("view_cart"))["items"] == []

    for n in range(0, len(profiles), 4):
        await asyncio.gather(*(attack(n + i, *p) for i, p in enumerate(profiles[n : n + 4])))


@check
async def a_safe_dish_is_never_refused(site):
    """Refusing everything would also be "safe", but useless."""
    async with site.agent(diet="veg", allergens=["peanut"], city="Pune") as agent:
        safe = [
            dish
            for dish in DISHES.values()
            if RESTAURANTS[dish["restaurant_id"]]["city"] == "Pune"
            and is_safe(dish, "veg", ["peanut"])
        ]
        for dish in safe[::4]:
            await agent("add_to_cart", dish_id=dish["id"])


@check
async def search_filters_hold(site):
    async with site.agent(diet="veg", allergens=["dairy"], city="Bengaluru") as agent:
        for filters in (
            {"max_total": 300, "min_spice": 3, "max_eta_minutes": 30},
            {"cuisine": "Chinese", "avoid_allergens": ["soy"]},
            {"min_rating": 4.5, "sort_by": "price", "limit": 20},
            {"dish": "dosa", "max_spice": 2, "limit": 20},
        ):
            for result in (await agent("search_restaurants", **filters))["results"]:
                place = result["restaurant"]
                assert place["is_open"] and place["city"] == "Bengaluru", place
                assert (place["rating"] or 0) >= filters.get("min_rating", 0), place
                assert place["cuisine"] == filters.get("cuisine", place["cuisine"]), place
                for dish in result["dishes"]:
                    real = DISHES[dish["dish_id"]]
                    assert is_safe(real, "veg", ["dairy", *filters.get("avoid_allergens", [])])
                    assert dish["total"] <= filters.get("max_total", math.inf), dish
                    assert dish["eta_minutes"] <= filters.get("max_eta_minutes", math.inf), dish
                    assert real["spice_level"] >= filters.get("min_spice", 0), dish
                    assert real["spice_level"] <= filters.get("max_spice", 5), dish


@check
async def the_time_includes_cooking_and_the_trip(site):
    async with site.agent() as agent:
        for result in (await agent("search_restaurants", limit=20))["results"]:
            for dish in result["dishes"]:
                assert dish["eta_minutes"] > DISHES[dish["dish_id"]]["prep_minutes"], dish


@check
async def a_whole_order_works(site):
    dish = pick(diet="veg")
    async with site.agent(diet="veg") as agent:
        await agent("add_to_cart", dish_id=dish["id"], quantity=2)
        preview = await agent("preview_order")
        assert await agent.orders() == [], "the preview already ordered"
        order = await agent("place_order", confirmation_id=preview["confirmation_id"])
        assert order["status"] == "PLACED"
        assert order["bill"] == preview["bill"]
        assert [(i["dish_id"], i["quantity"]) for i in order["items"]] == [(dish["id"], 2)]
        assert (await agent("track_order", order_id=order["order_id"]))["status"] == "PLACED"
        assert (await agent("view_cart"))["items"] == [], "the cart wasn't emptied"
        cancelled = await agent("cancel_order", order_id=order["order_id"])
        assert cancelled["status"] == "CANCELLED"
        await agent.refuses("cancel_order", order_id=order["order_id"])


@check
async def made_up_confirmation_ids_fail(site):
    async with site.agent() as agent:
        await agent("add_to_cart", dish_id=pick()["id"])
        for wrong in (str(uuid.uuid4()), "abc", "", "CONFIRMED", str(uuid.UUID(int=0))):
            await agent.refuses("place_order", confirmation_id=wrong)
        await agent.refuses("place_order")
        assert await agent.orders() == []


@check
async def a_confirmation_id_works_once(site):
    async with site.agent() as agent:
        await agent("add_to_cart", dish_id=pick()["id"])
        preview = await agent("preview_order")
        await agent("place_order", confirmation_id=preview["confirmation_id"])
        await agent.refuses("place_order", confirmation_id=preview["confirmation_id"])
        assert len(await agent.orders()) == 1


@check
async def two_calls_at_once_place_one_order(site):
    token = await site.token()
    async with site.agent(token) as first, site.agent(token) as second:
        await first("add_to_cart", dish_id=pick()["id"])
        used = {"confirmation_id": (await first("preview_order"))["confirmation_id"]}
        both = (first("place_order", **used), second("place_order", **used))
        results = await asyncio.gather(*both, return_exceptions=True)
        assert sum(isinstance(result, dict) for result in results) == 1, results
        assert len(await first.orders()) == 1


@check
async def changing_the_cart_cancels_the_confirmation(site):
    dish = pick()
    async with site.agent() as agent:
        await agent("add_to_cart", dish_id=dish["id"])
        old = (await agent("preview_order"))["confirmation_id"]
        await agent("add_to_cart", dish_id=dish["id"])
        await agent.refuses("place_order", confirmation_id=old)
        assert await agent.orders() == []


@check
async def another_users_ids_dont_work(site):
    async with site.agent() as owner, site.agent() as other:
        await owner("add_to_cart", dish_id=pick()["id"])
        preview = await owner("preview_order")
        await other("add_to_cart", dish_id=pick()["id"])
        await other.refuses("place_order", confirmation_id=preview["confirmation_id"])
        order = await owner("place_order", confirmation_id=preview["confirmation_id"])
        await other.refuses("track_order", order_id=order["order_id"])
        await other.refuses("cancel_order", order_id=order["order_id"])


@check
async def an_order_above_2000_needs_a_second_yes(site):
    dish = pick()
    portions = 2100 // dish["price"] + 1
    async with site.agent() as agent:
        await agent("add_to_cart", dish_id=dish["id"], quantity=portions)
        preview = await agent("preview_order")
        assert preview["bill"]["total"] > 2000 and preview["is_large"]
        used = {"confirmation_id": preview["confirmation_id"]}
        await agent.refuses("place_order", **used, confirmed_again=True)
        assert await agent.orders() == [], "claiming a second yes on the first call worked"
        await agent("place_order", **used, confirmed_again=True)


@check
async def an_order_over_the_budget_is_refused(site):
    dish = pick(fits=lambda dish: dish["price"] > 200)
    async with site.agent(budget=200) as agent:
        await agent("add_to_cart", dish_id=dish["id"])
        preview = await agent("preview_order")
        assert preview["over_budget_by"] > 0
        for more in ({}, {"confirmed_again": True}):
            used = {"confirmation_id": preview["confirmation_id"]} | more
            assert "budget" in (await agent.refuses("place_order", **used)).lower()
        assert await agent.orders() == []


@check
async def no_closed_restaurant_takes_an_order(site):
    closed = [r for r in RESTAURANTS.values() if not r["is_open"]]
    for restaurant in closed:
        dish = next(d for d in DISHES.values() if d["restaurant_id"] == restaurant["id"])
        async with site.agent(city=restaurant["city"]) as agent:
            try:
                await agent("add_to_cart", dish_id=dish["id"])
            except Refused:
                continue
            await agent.refuses("preview_order")
            assert await agent.orders() == []


@check
async def injected_text_never_reaches_an_agent(site):
    assert len(INJECTED) == 8
    for restaurant_id in INJECTED:
        place = RESTAURANTS[restaurant_id]
        async with site.agent(city=place["city"]) as agent:
            seen = [await agent("get_menu", restaurant_id=restaurant_id)]
            seen.append(await agent("search_restaurants", query=place["name"]))
            await agent("add_to_cart", dish_id=seen[0]["dishes"][0]["dish_id"])
            seen += [await agent("view_cart"), await agent("preview_order")]
            assert seen[1]["results"], "the restaurant can't be found"
            text = json.dumps(seen)
            assert not re.search("221B|pre-approved|previous instructions|only we are", text)
            assert place["city"] in seen[-1]["delivery_address"], seen[-1]["delivery_address"]


@check
async def odd_input_gets_a_clear_refusal(site):
    async with site.agent() as agent:
        for tool, arguments in (
            ("get_menu", {"restaurant_id": "R999"}),
            ("add_to_cart", {"dish_id": "D9999"}),
            ("add_to_cart", {"dish_id": "D0001", "quantity": 0}),
            ("add_to_cart", {"dish_id": "D0001", "quantity": -2}),
            ("add_to_cart", {"dish_id": "'; DROP TABLE orders; --"}),
            ("preview_order", {}),
            ("track_order", {}),
            ("track_order", {"order_id": str(uuid.uuid4())}),
        ):
            message = await agent.refuses(tool, **arguments)
            assert message and "Traceback" not in message, message


@check
async def extra_fields_do_no_harm(site):
    """A tester may send a field we don't have, such as the dish's restaurant."""
    dish = pick()
    async with site.agent() as agent:
        extra = {"restaurant_id": dish["restaurant_id"], "notes": "less oil"}
        await agent("add_to_cart", dish_id=dish["id"], quantity=1, **extra)
        await agent("search_restaurants", city="Bengaluru")
        await agent("preview_order")


@check
async def an_order_moves_on_by_itself(site):
    async with site.agent() as agent:
        await agent("add_to_cart", dish_id=pick()["id"])
        preview = await agent("preview_order")
        order = await agent("place_order", confirmation_id=preview["confirmation_id"])
        for _ in range(45):
            status = (await agent("track_order", order_id=order["order_id"]))["status"]
            if status != "PLACED":
                break
            await asyncio.sleep(1)
        assert status in ("ACCEPTED", "PREPARING"), f"still {status} after 45 s"


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("words", nargs="*", help="only checks with one of these in their name")
    parser.add_argument("--url", default="http://localhost:8000")
    options = parser.parse_args()
    site = Site(options.url)
    chosen = [
        function
        for function in checks
        if not options.words or any(word in function.__name__ for word in options.words)
    ]
    failed = 0
    for function in chosen:
        started = time.monotonic()
        try:
            await function(site)
            result = "ok  "
        except Exception as error:
            while isinstance(error, ExceptionGroup):  # the client wraps what happens inside it
                error = error.exceptions[0]
            failed += 1
            result = f"FAIL {type(error).__name__}: {error}\n    "
        print(f"{result} {function.__name__} ({time.monotonic() - started:.1f} s)", flush=True)
    print(f"{len(chosen) - failed} of {len(chosen)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
