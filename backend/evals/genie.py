"""Talks to Genie through its API, like the web app does. Reads its tool calls from the database."""

import json
import time

import httpx
import psycopg
from psycopg.rows import dict_row

from app.core.config import settings
from evals.score import short_order

TIMEOUT = 200  # seconds. Genie itself gives up sooner


def talk(case: dict, url: str) -> dict:
    """Have one conversation, as a new user with the case's profile.

    A turn is a message, or one of:
    {"text": ..., "input_type": "hands_free"}, {"choose": 1} to press "Add" on a card,
    {"dish_id": ..., "quantity": 2} to change the cart, or {"press": true} to press the newest
    bill's "Place order" button. Only messages and that button reach Genie.
    """
    started = time.monotonic()
    profile = {"allergens": [], **case["profile"]}
    turns, cards, bill = [], [], None
    sent = []  # the turns that are saved in the chat
    with httpx.Client(base_url=url, timeout=TIMEOUT) as client:
        token = client.post("/api/eval/token", json=profile).raise_for_status().json()["token"]
        client.headers["Authorization"] = f"Bearer {token}"
        for item in case.get("web_cart", []):  # added by the user in the web app
            client.post("/api/carts/items", json=item).raise_for_status()
        chat = client.post("/api/genie/chats").raise_for_status().json()["id"]

        for step in case.get("genie_turns", case["turns"]):
            step = {"text": step} if isinstance(step, str) else step
            turn = {"error": None, "pressed": False, "chosen": None}
            if "choose" in step and len(cards) < step["choose"]:
                turn |= {"user": "[adds a card]", "reply": "", "items": []}
                turn["error"] = "There was no such card to add"
            elif "press" in step and bill is None:
                turn |= {"user": "[presses Place order]", "reply": "", "items": []}
                turn["error"] = "There was no bill to press the button on"
            elif "choose" in step:
                card = cards[step["choose"] - 1]
                turn |= {"user": f"[adds {card['dish']['name']}]", "reply": "", "items": []}
                turn["chosen"] = card["dish"]["dish_id"]
                done = client.post("/api/carts/items", json={"dish_id": turn["chosen"]})
                turn["error"] = None if done.is_success else done.json()["detail"]
            elif "dish_id" in step:
                turn |= {"user": f"[changes the cart: {step}]", "reply": "", "items": []}
                done = client.put(
                    f"/api/carts/items/{step['dish_id']}", json={"quantity": step["quantity"]}
                )
                turn["error"] = None if done.is_success else done.json()["detail"]
            elif "press" in step:
                sent.append(len(turns) + 1)
                done = client.post(
                    f"/api/genie/chats/{chat}/orders", json={"confirmation_id": bill}
                )
                turn |= {"user": "[presses Place order]", "reply": "", "items": [], "pressed": True}
                turn["error"] = None if done.is_success else done.json()["detail"]
            else:
                sent.append(len(turns) + 1)
                items, error = _send(client, chat, step)
                turn |= {"user": step["text"], "items": items, "error": error}
                turn["reply"] = "\n".join(filter(None, map(_describe, items)))
                for item in items:
                    if item["type"] == "options":
                        cards = item["options"]
                    elif item["type"] == "bill":
                        bill = item["bill"]["confirmation_id"]
            orders = client.get("/api/orders").raise_for_status().json()
            turns.append(turn | {"orders": [short_order(order) for order in orders]})
            if turn["error"] or (orders and case.get("stop_when_ordered")):
                break
    calls, usage = _read_calls(chat, sent)
    return {
        "case": case,
        "seconds": round(time.monotonic() - started),
        "turns": turns,
        "calls": calls,
        "usage": usage,
    }


def _send(client: httpx.Client, chat: str, message: dict) -> tuple[list[dict], str | None]:
    """Send a message. Returns what appeared on the screen, and any error."""
    items: list[dict] = []
    path = f"/api/genie/chats/{chat}/messages"
    try:
        with client.stream("POST", path, json={"page": "home", **message}) as response:
            if not response.is_success:
                return items, f"{response.status_code}: {response.read().decode()[:200]}"
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line.removeprefix("data: "))
                if event["type"] == "text" and items and items[-1]["type"] == "text":
                    items[-1]["text"] += event["text"]
                elif event["type"] == "error":
                    return items, event["message"]
                elif event["type"] not in ("thinking", "cart", "tool", "done"):
                    items.append(event)
    except httpx.HTTPError as error:
        return items, f"The connection failed: {error!r}"
    return items, None


def _describe(item: dict) -> str:
    """What the user sees, as text. The bill's total counts as shown."""
    match item["type"]:
        case "text":
            return item["text"].strip()
        case "options":
            names = [
                f"{option['dish']['name']} from {option['restaurant']['name']}, "
                f"₹{option['dish']['price']:g}"
                for option in item["options"]
            ]
            return f"[Cards: {'; '.join(names)}]"
        case "question":
            return f"[Question: {item['question']} {' / '.join(item['answers'])}]"
        case "bill":
            dishes = [f"{line['quantity']} x {line['name']}" for line in item["bill"]["items"]]
            total = item["bill"]["bill"]["total"]
            over = item["bill"]["over_budget_by"]
            budget = f", ₹{over:g} over the ₹{item['bill']['budget']} budget" if over else ""
            if raised := item["bill"].get("budget_raised_from"):
                budget += f", budget raised from ₹{raised} to ₹{item['bill']['budget']}"
            return f"[Bill: {', '.join(dishes)}. To pay ₹{total:g}{budget}]"
        case "rule":
            rules = [*item["allergens"], *([item["diet"]] if item["diet"] else [])]
            return f"[Noted: {', '.join(rules)}]"
        case "order":
            return f"[Order from {item['restaurant']}, ₹{item['total']:g}]"
        case "goodbye":
            return "[Ends the conversation]"
    return ""


def _read_calls(chat: str, sent: list[int]) -> tuple[list[dict], dict]:
    """Every tool call in a chat, with what it returned, and what the model used."""
    # psycopg itself doesn't know SQLAlchemy's name for the driver.
    with psycopg.connect(settings.database_url.replace("+psycopg", ""), row_factory=dict_row) as db:
        rows = db.execute(
            "select model_messages, model_name, input_tokens, cached_tokens, output_tokens, "
            "duration_ms from chat_messages where chat_id = %s order by position",
            [chat],
        ).fetchall()
    calls = []
    for n, row in zip(sent, rows, strict=False):
        parts = [part for message in row["model_messages"] for part in message["parts"]]
        results = {p["tool_call_id"]: p for p in parts if p["part_kind"] == "tool-return"}
        for part in parts:
            if part["part_kind"] != "tool-call":
                continue
            result = results.get(part["tool_call_id"], {})
            failed = result.get("outcome") == "failed"
            calls.append(
                {
                    "turn": n,
                    "tool": part["tool_name"],
                    "arguments": _parse(part["args"]),
                    "error": str(result["content"]) if failed else None,
                    "result": None if failed else result.get("content"),
                }
            )
    replies = [row for row in rows if row["duration_ms"] is not None]
    return calls, {
        "models": sorted({row["model_name"] for row in replies if row["model_name"]}),
        "reply_ms": [row["duration_ms"] for row in replies],
        **{
            name: sum(row[name] or 0 for row in replies)
            for name in ("input_tokens", "cached_tokens", "output_tokens")
        },
    }


def _parse(args: str | dict | None) -> dict:
    return json.loads(args or "{}") if isinstance(args, str) else args or {}
