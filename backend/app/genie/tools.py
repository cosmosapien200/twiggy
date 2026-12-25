"""Genie's own tools. They only affect the chat, so they aren't in the MCP server."""

from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.toolsets import FunctionToolset

from app.catalog.service import find_cheaper_twins, get_dishes
from app.core import db
from app.core.types import CatalogId
from app.genie.guard import find_unsafe
from app.genie.rules import add_rules
from app.genie.schemas import GoodbyeEvent, Option, OptionsItem, QuestionItem
from app.genie.turn import Turn
from app.mcp.schemas import AgentDish, AgentRestaurant
from app.profile.schemas import AllergenLabels
from app.safety.types import Allergen, Diet
from app.search.service import get_menu

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


async def show_options(
    ctx: RunContext[Turn],
    dish_ids: Annotated[list[CatalogId], Field(min_length=1, max_length=3)],
) -> dict[str, Any]:
    """Show up to 3 dishes as cards with an Add button. Then ask which one they want.

    Only works with dish ids from tool results in this chat. The cards show each dish's price,
    rating, allergens and delivery time.
    """
    turn = ctx.deps
    if unknown := [dish_id for dish_id in dish_ids if dish_id not in turn.seen_dishes]:
        raise ToolFailed(f"No tool result has these ids: {', '.join(unknown)}. Search first")
    options = []
    async with db.SessionLocal() as session:
        # A restaurant can sell several dishes with the same name. Side by side they look like a
        # mistake, and choosing one by its name could mean any. So only the cheapest is shown.
        twins = await find_cheaper_twins(session, dish_ids)
        wanted = list(dict.fromkeys(twins[id].id if id in twins else id for id in dish_ids))
        turn.seen_dishes.update(wanted)
        dishes = await get_dishes(session, wanted)
        # Some even cost the same. Then any one of them will do.
        found_ids = [id for id in wanted if id in dishes]
        same = {(dishes[id].restaurant_id, dishes[id].name): id for id in reversed(found_ids)}
        wanted = [id for id in wanted if id not in dishes or id in same.values()]
        unsafe = find_unsafe(turn.rules, dishes.values())
        # The menu has today's prices, and applies the profile's rules.
        menus = {
            restaurant_id: await get_menu(session, turn.user_id, restaurant_id)
            for restaurant_id in {dish.restaurant_id for dish in dishes.values()}
        }
    for dish_id in wanted:
        menu = menus.get(dishes[dish_id].restaurant_id) if dish_id in dishes else None
        found = next((dish for dish in menu.dishes if dish.id == dish_id), None) if menu else None
        if menu is None or found is None:
            raise ToolFailed(f"{dish_id} isn't available any more. Show other dishes")
        if reason := found.unsafe_reason or unsafe.get(dish_id):
            raise ToolFailed(f"{found.name} isn't safe for the user. {reason}. Leave it out")
        options.append(
            Option(restaurant=AgentRestaurant.of(menu.restaurant), dish=AgentDish.of(found))
        )
    turn.send(OptionsItem(options=options))
    return {
        "shown": [
            {
                "dish_id": card.dish.dish_id,
                "name": card.dish.name,
                "restaurant": card.restaurant.name,
                "price": card.dish.price,
            }
            for card in options
        ],
        "next": "If they name one of these, use exactly its dish_id. They can also add it",
    }


async def ask_user(
    ctx: RunContext[Turn],
    question: Question,
    answers: Annotated[
        list[ShortText],
        Field(min_length=2, max_length=4, description="Short answers, shown as buttons"),
    ],
) -> None:
    """Ask one short question, with answers to tap. The user can also type their own.

    Use it when a request is too vague to search for. It ends your message.
    """
    ctx.deps.send(QuestionItem(question=question, answers=answers))


async def note_diet_or_allergy(
    ctx: RunContext[Turn],
    allergens: Annotated[
        AllergenLabels, Field(description='What they are allergic to, such as "peanut"')
    ] = [],  # noqa: B006  (never changed, and it keeps the default in the tool's schema)
    diet: Annotated[
        Literal["veg", "jain", "eggetarian"] | None,
        Field(description="Only if someone who will eat this food follows it"),
    ] = None,
) -> dict[str, Any]:
    """Note an allergy or diet that the user mentions, for them or for someone eating with them.

    It applies to everything in this chat from now on. Use it only for what can't be eaten, never
    for a wish such as "something veg today" or "no onions". Search again after it.
    """
    turn = ctx.deps
    if not allergens and diet is None:
        raise ToolFailed("Give at least one allergen, or a diet")
    async with db.SessionLocal() as session:
        await add_rules(
            session, turn, {Allergen(label) for label in allergens}, Diet(diet) if diet else None
        )
    return {
        "allergens": sorted({*turn.profile.allergens, *turn.rules.allergens}),
        "diet": (turn.rules.diet or turn.profile.diet).value,
        "next": "Search again before you suggest or add anything",
    }


async def end_conversation(ctx: RunContext[Turn]) -> dict[str, Any]:
    """End the spoken conversation, which turns the user's microphone off.

    Only when they say goodbye, or that they need nothing more. Not when they only say no to a
    dish, a bill or an order, and not if anything they asked for is still left to do.
    """
    ctx.deps.send(GoodbyeEvent())
    return {"next": "Say a short, warm goodbye, and ask nothing"}


own_tools = FunctionToolset[Turn](tools=[show_options, note_diet_or_allergy, end_conversation])
