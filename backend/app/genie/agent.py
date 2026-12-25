"""The agent, and the wrapper that applies our rules around every tool it calls."""

import json
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID, uuid4

import httpx2
from pydantic import TypeAdapter, ValidationError
from pydantic_ai import Agent, RunContext, ToolOutput
from pydantic_ai.exceptions import ModelRetry, ToolFailed
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import AbstractToolset, CombinedToolset, ToolsetTool, WrapperToolset
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cart.service import get_carts
from app.catalog.service import find_cheaper_twins, get_dishes
from app.core import db
from app.core.money import show_rupees
from app.genie.guard import find_asked_again, find_unsafe, why_not_order
from app.genie.labels import done_label, failed_label, running_label
from app.genie.models import ChatBill, ChatMessage, InputType
from app.genie.prompt import INSTRUCTIONS
from app.genie.rules import add_rules
from app.genie.schemas import BillItem, CartEvent, OrderItem, ToolItem
from app.genie.tools import ask_user, own_tools
from app.genie.turn import Turn
from app.mcp.schemas import AgentPreview
from app.orders.service import BillFacts, get_bill_facts
from app.profile.schemas import BudgetRupees
from app.profile.service import get_customer, set_budget
from app.safety.allergens import parse_allergens
from app.safety.types import Diet

MAX_TOOL_CALLS = 15
MCP_URL = "http://twiggy/mcp"  # never leaves this process, so the host doesn't matter
MAX_RESTAURANTS = 20  # the most that search_restaurants returns

# How the MCP server describes this tool suits agents with no "Place order" button.
PLACE_ORDER = """\
Place the order that the user agreed to. Call this only when they said yes to a bill that you \
showed in an earlier message. It is refused if the bill is new or has changed. Above ₹2,000 it is \
also refused after their first yes: ask them again, and call it once more after they reply yes."""

# Other agents may only raise a budget when the user says so. Here the bill card tells the user.
SET_BUDGET = """\
Set the most the user will pay for their next order. Bills above it can't be ordered. Call it when \
they give a budget or change it. If you raise it, tell them: the bill shows the change too, and \
they must say yes to that bill. After the next order, their usual budget applies again."""

QUANTITY = """\
How many the user wants. Null if their message leaves any doubt about it: then you will ask them. \
1 only if they gave no number."""

# A reply ends with text, with a question card, or with nothing if a card already says it all.
agent = Agent(
    deps_type=Turn,
    output_type=[str, ToolOutput(ask_user, name="ask_user"), None],
    instructions=INSTRUCTIONS,
    retries=2,
)


@agent.instructions
def _about_the_user(ctx: RunContext[Turn]) -> str:
    return ctx.deps.about_user


@agent.output_validator
def _show_what_was_found(ctx: RunContext[Turn], output: str | None) -> str | None:
    """Send back a reply that only talks about dishes, because the user needs cards to pick from.

    It looks at what happened in this reply, never at the words in it.
    """
    turn = ctx.deps
    if turn.must_show_dishes and turn.tool_calls < MAX_TOOL_CALLS:
        turn.was_told_to_show = True
        raise ModelRetry(
            "The user hasn't seen this reply, because it has no cards. You found dishes: call "
            "show_options with the ids of up to 3 that fit best, then write your reply again. If "
            "none is worth offering, just write your reply again"
        )
    return output


def connect_tools(mcp_app: Any, token: str) -> tuple[AbstractToolset[Turn], httpx2.AsyncClient]:
    """Genie's tools for one user. Close the client afterwards.

    The shopping tools come from our own MCP server, through its real endpoint and with the user's
    own token. So Genie can do nothing that another agent with this token couldn't.
    """
    client = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(mcp_app), headers={"Authorization": f"Bearer {token}"}
    )
    shopping = MCPToolset(MCP_URL, http_client=client, tool_error_behavior="failed")
    return GuardedTools(CombinedToolset([shopping, own_tools])), client


@dataclass
class GuardedTools(WrapperToolset[Turn]):
    async def get_tools(self, ctx: RunContext[Turn]) -> dict[str, ToolsetTool[Turn]]:
        tools = await super().get_tools(ctx)
        if ctx.deps.input_type != InputType.HANDS_FREE:  # there is no conversation to end
            del tools["end_conversation"]
        place = tools["place_order"]
        tools["place_order"] = replace(place, tool_def=_describe_place_order(place.tool_def))
        add = tools["add_to_cart"]
        tools["add_to_cart"] = replace(add, tool_def=_require_quantity(add.tool_def))
        budget = tools["set_budget"]
        tools["set_budget"] = replace(
            budget, tool_def=replace(budget.tool_def, description=SET_BUDGET)
        )
        return tools

    async def call_tool(
        self, name: str, tool_args: dict[str, Any], ctx: RunContext[Turn], tool: ToolsetTool[Turn]
    ) -> Any:
        turn = ctx.deps
        tool_args = _parse_text_values(tool_args, tool.tool_def.parameters_json_schema)
        async with turn.tool_lock:
            if turn.is_stopping:  # it was waiting for another tool when the user pressed stop
                raise ToolFailed("The user stopped this reply")
            turn.tool_calls += 1
            if turn.tool_calls > MAX_TOOL_CALLS:
                raise ToolFailed(
                    "You have used all your tool calls for this message. Tell the user what you "
                    "have found so far, and what is left to do"
                )
            step = ToolItem(
                id=uuid4(), name=name, label=running_label(name, tool_args), state="running"
            )
            turn.send(step)
            try:
                args = await _check_call(turn, name, tool_args)
                result = await super().call_tool(name, args, ctx, tool)
                result = _tidy_amounts(
                    await _check_result(turn, name, tool_args, result, args.get("dish_id"))
                )
            except BaseException:
                failed = {"label": failed_label(name), "state": "failed"}
                turn.send(step.model_copy(update=failed))
                raise
            done = {"label": done_label(name, args, result), "state": "done"}
            turn.send(step.model_copy(update=done))
            if ctx.tool_call_id:
                turn.results[ctx.tool_call_id] = result
            return result


def _parse_text_values(args: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Turn "3" into 3 where a tool takes no text. Some models, such as Sarvam, quote numbers."""
    parsed = dict(args)
    for name, value in args.items():
        wanted = schema.get("properties", {}).get(name, {})
        types = {option.get("type") for option in wanted.get("anyOf", [wanted])}
        if isinstance(value, str) and not types & {"string", None}:
            with suppress(ValueError):  # the tool itself explains what is wrong with the rest
                parsed[name] = json.loads(value)
    return parsed


def _describe_place_order(tool: ToolDefinition) -> ToolDefinition:
    schema = tool.parameters_json_schema
    only_id = {"confirmation_id": schema["properties"]["confirmation_id"]}
    return replace(
        tool, description=PLACE_ORDER, parameters_json_schema=schema | {"properties": only_id}
    )


def _require_quantity(tool: ToolDefinition) -> ToolDefinition:
    """Other agents can leave it out, for 1. Genie must give a number, or say that it isn't sure.

    Sarvam took "Order 16 idlis" for order number 16, left the quantity out, and 1 was added.
    """
    schema = tool.parameters_json_schema
    number = {k: v for k, v in schema["properties"]["quantity"].items() if k != "default"}
    quantity = {"anyOf": [number, {"type": "null"}], "description": QUANTITY}
    properties = schema["properties"] | {"quantity": quantity}
    required = [*schema["required"], "quantity"]
    return replace(
        tool, parameters_json_schema=schema | {"properties": properties, "required": required}
    )


async def _check_call(turn: Turn, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Refuse a call that breaks a rule, or return the arguments to use."""
    match name:
        case "search_restaurants":
            await _keep_as_budget(turn, args.get("max_total"))
            return await _add_rules_to_search(turn, args)
        case "add_to_cart":
            if args.get("quantity") is None:
                raise ToolFailed(
                    "Not added, because you didn't say how many. If the user's message leaves any "
                    "doubt, call ask_user with one short question. If they gave no number, add 1"
                )
            args = await _use_cheapest_twin(turn, args)
            await _require_safe(turn, args.get("dish_id"))
        case "update_cart_item" if args.get("quantity") != 0:
            await _require_safe(turn, args.get("dish_id"))
        case "place_order":
            return await _require_agreed(turn, args.get("confirmation_id"))
    return args


async def _check_result(
    turn: Turn, name: str, args: dict[str, Any], result: Any, used_dish: str | None
) -> Any:
    """Apply the chat's rules to what came back, and show what the user should see.

    args are the model's own. used_dish is the dish that was really used, if there was one.
    """
    dishes = list(_dishes_in(result))
    turn.seen_dishes.update(dish["dish_id"] for dish in dishes)
    async with db.SessionLocal() as session:
        found = await get_dishes(session, {dish["dish_id"] for dish in dishes})
        unsafe = find_unsafe(turn.rules, found.values())
        for dish in dishes:
            if "unsafe_reason" in dish and dish["dish_id"] in unsafe:
                dish["unsafe_reason"] = dish["unsafe_reason"] or unsafe[dish["dish_id"]]

        match name:
            case "search_restaurants":
                _leave_out_unsafe(result, args.get("limit") or 5)
                turn.has_unshown_dishes = bool(result["results"] or result["alternatives"])
            case "get_menu":
                turn.has_unshown_dishes = True
            case "add_to_cart" | "update_cart_item":
                turn.send(CartEvent())
                if args.get("dish_id") != used_dish:
                    result["note"] = (
                        "The restaurant sells two dishes with this name, and the cheaper one was "
                        "added. The other is on its menu page, if they ask"
                    )
            case "set_budget":
                await _tell_of_raise(session, turn, result)
            case "preview_order":
                if bad := [dish["name"] for dish in dishes if dish["dish_id"] in unsafe]:
                    raise ToolFailed(
                        f"No bill was shown, because of what the user can't have: {', '.join(bad)}."
                        " Remove it from the cart, tell them, and offer something safe instead"
                    )
                return await _show_bill(session, turn, result)
            case "place_order":
                turn.send(CartEvent())
                turn.send(_order_item(result))
            case "track_order" | "cancel_order":
                turn.send(_order_item(result))
    return result


async def _add_rules_to_search(turn: Turn, args: dict[str, Any]) -> dict[str, Any]:
    """Apply the chat's rules to a search, and remember an allergy that is only mentioned here."""
    try:
        mentioned = parse_allergens(args.get("avoid_allergens") or [])
    except ValueError as error:
        raise ToolFailed(str(error)) from error
    if mentioned:
        async with db.SessionLocal() as session:
            await add_rules(session, turn, mentioned)
    args = args | {"avoid_allergens": sorted(turn.rules.allergens | mentioned)}
    match turn.rules.diet:
        case Diet.JAIN:
            args["jain_only"] = True
        case Diet.VEG:
            args["veg_only"] = True
        case Diet.EGGETARIAN:
            # The search has no filter for this. Get more, because meat is left out afterwards.
            args["limit"] = MAX_RESTAURANTS
    return args


def _leave_out_unsafe(result: dict[str, Any], limit: int) -> None:
    for key in ("results", "alternatives"):
        for found in result[key]:
            found["dishes"] = [dish for dish in found["dishes"] if not dish["unsafe_reason"]]
        result[key] = [found for found in result[key] if found["dishes"]][:limit]


async def _use_cheapest_twin(turn: Turn, args: dict[str, Any]) -> dict[str, Any]:
    """Add the cheapest of any dishes with the same name at one restaurant.

    A search lists only some dishes, so the model may not know of the others, and asking the user
    to choose between two equal names only confuses them. A dish they already have stays as it is.
    """
    dish_id = args.get("dish_id")
    if not dish_id:
        return args
    async with db.SessionLocal() as session:
        twin = (await find_cheaper_twins(session, {dish_id})).get(dish_id)
        carts = await get_carts(session, turn.user_id) if twin else []
    if twin is None or any(item.dish_id == dish_id for cart in carts for item in cart.items):
        return args
    return args | {"dish_id": twin.id}


async def _require_safe(turn: Turn, dish_id: str | None) -> None:
    async with db.SessionLocal() as session:
        dishes = await get_dishes(session, {dish_id} if dish_id else set())
    for reason in find_unsafe(turn.rules, dishes.values()).values():
        raise ToolFailed(
            f"Not added, because of what the user said in this chat. {reason}. Offer something "
            "safe instead"
        )


async def _keep_as_budget(turn: Turn, max_total: Any) -> None:
    """Make a search's price limit the user's budget, if they have none.

    Models often search with the budget that the user gave, but forget to set it. Then nothing would
    say that a dearer order is over it.
    """
    try:
        rupees = TypeAdapter(BudgetRupees).validate_python(max_total, strict=True)
    except ValidationError:
        return  # there is no limit, or the search itself says what is wrong with it
    async with db.SessionLocal() as session:
        if (await get_customer(session, turn.user_id)).budget_paise is None:
            await set_budget(session, turn.user_id, rupees)


async def _tell_of_raise(session: AsyncSession, turn: Turn, result: dict[str, Any]) -> None:
    before = (await get_customer(session, turn.user_id)).budget_raised_from_paise
    if before is not None:
        result["raised_from"] = before // 100
        result["next"] = (
            f"Tell the user that you raised their budget from {show_rupees(before)}. If they have "
            "just said yes to a bill that was over it, call place_order now. Otherwise the next "
            "bill shows the change, and they must say yes to that bill"
        )


async def _require_agreed(turn: Turn, confirmation_id: str | None) -> dict[str, Any]:
    """Only let an order through if the user could have agreed to exactly this bill.

    Returns the arguments for place_order. The model can't say that the user agreed twice to a large
    order: that is only true if they were asked again in an earlier message.
    """
    try:
        wanted = UUID(str(confirmation_id))
    except ValueError as error:
        raise ToolFailed("Use the confirmation_id from preview_order") from error
    async with db.SessionLocal() as session:
        earlier, now = await _load_shown_bills(session, turn)
        bill = (await get_bill_facts(session, turn.user_id, {wanted})).get(wanted)
        if bill is None:
            raise ToolFailed("Unknown confirmation id. Call preview_order first")
        customer = await get_customer(session, turn.user_id)
        if refusal := why_not_order(
            bill, earlier, now, turn.input_type, turn.text, customer.known_budget_paise
        ):
            raise ToolFailed(refusal)
        budget = customer.budget_paise
        if budget is not None and bill.total_paise > budget:
            # The bill card said so, which means that one yes is enough if the user meant that.
            raise ToolFailed(
                f"Not placed yet. The bill is {show_rupees(bill.total_paise)} and their budget is "
                f"{show_rupees(budget)}. If their latest message agrees to that bill, call "
                "set_budget with its total and then place_order again. If not, ask them"
            )
        dishes = await get_dishes(session, bill.quantities.keys())
        if unsafe := find_unsafe(turn.rules, dishes.values()):
            names = ", ".join(dishes[dish_id].name for dish_id in unsafe)
            raise ToolFailed(
                f"Not placed, because of what the user said in this chat: {names}. Remove it, "
                "offer something safe, and show the new bill"
            )
        message_at = (await session.get_one(ChatMessage, turn.message_id)).created_at
    asked = find_asked_again(bill, earlier, message_at)
    return {
        "confirmation_id": str((asked or bill).confirmation_id),
        "confirmed_again": asked is not None,
    }


async def _load_shown_bills(
    session: AsyncSession, turn: Turn
) -> tuple[list[BillFacts], list[BillFacts]]:
    """The bills shown in this chat's earlier messages, and in this one. The latest are last."""
    rows = await session.execute(
        select(ChatBill.confirmation_id, ChatMessage.position)
        .join(ChatMessage, ChatMessage.id == ChatBill.message_id)
        .where(ChatMessage.chat_id == turn.chat_id)
        .order_by(ChatBill.id)
    )
    shown = [(confirmation_id, position) for confirmation_id, position in rows]
    facts = await get_bill_facts(session, turn.user_id, {bill_id for bill_id, _ in shown})
    earlier = [facts[bill_id] for bill_id, position in shown if position < turn.position]
    now = [facts[bill_id] for bill_id, position in shown if position == turn.position]
    return earlier, now


async def _show_bill(session: AsyncSession, turn: Turn, result: dict[str, Any]) -> dict[str, Any]:
    bill = AgentPreview.model_validate(result)
    session.add(ChatBill(message_id=turn.message_id, confirmation_id=bill.confirmation_id))
    await session.commit()
    turn.send(BillItem(bill=bill))
    if turn.input_type == InputType.HANDS_FREE:
        ask = 'ask them to say "Yes, place the order"'
    else:
        ask = "ask if you should place the order"
    if bill.budget_raised_from:
        ask = (
            f"that you raised their budget from ₹{bill.budget_raised_from} to ₹{bill.budget}, {ask}"
        )
    if bill.over_budget_by:
        ask = f"that it is ₹{bill.over_budget_by:g} over their ₹{bill.budget} budget, and {ask}"
    return result | {"next": f"The bill is on the user's screen. Say the total, and {ask}"}


def _tidy_amounts(value: Any) -> Any:
    """Turn 115.0 into 115, or the model writes "₹115.0" to the user."""
    if isinstance(value, dict):
        return {key: _tidy_amounts(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [_tidy_amounts(inner) for inner in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _order_item(order: dict[str, Any]) -> OrderItem:
    return OrderItem(
        order_id=order["order_id"], restaurant=order["restaurant"], total=order["bill"]["total"]
    )


def _dishes_in(value: Any) -> Iterator[dict[str, Any]]:
    """Every dish in a tool result, however deep."""
    if isinstance(value, dict):
        if "dish_id" in value:
            yield value
        for inner in value.values():
            yield from _dishes_in(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _dishes_in(inner)


def dish_ids_in(value: Any) -> set[str]:
    return {dish["dish_id"] for dish in _dishes_in(value)}
