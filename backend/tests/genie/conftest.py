import asyncio
import json
from collections.abc import AsyncIterator, Callable, Sequence
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from app.core import db
from app.genie import llm
from app.main import api
from app.mcp.http import McpEndpoint
from tests.conftest import open_session
from tests.helpers import new_user

Call = tuple[str, dict[str, Any]]
Step = str | list[Call] | Callable[[list[ModelMessage]], "Step"]


class FakeModel:
    """Follows a script instead of thinking: each step is what it says, or the tools it calls."""

    def __init__(self) -> None:
        self.steps: list[Step] = []
        self.raw: Any = None  # for the step "raw", which can mix words and calls
        self.requests: list[tuple[list[ModelMessage], AgentInfo]] = []

    async def stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        self.requests.append((messages, info))
        step = self.steps.pop(0)
        if callable(step):
            step = step(messages)
        if asyncio.iscoroutine(step):
            step = await step
        if step == "raw":
            async for part in self.raw(messages, info):
                yield part
            return
        if isinstance(step, str):
            for word in step.split(" "):
                yield word + " "
            return
        for index, (name, args) in enumerate(step):
            yield {index: DeltaToolCall(name=name, json_args=json.dumps(args))}


def result_of(messages: Sequence[ModelMessage], tool: str) -> Any:
    """What a tool returned the last time it was called."""
    return next(
        part.content
        for message in reversed(messages)
        if isinstance(message, ModelRequest)
        for part in reversed(message.parts)
        if isinstance(part, ToolReturnPart) and part.tool_name == tool
    )


def place_last_bill(messages: Sequence[ModelMessage]) -> Step:
    bill = result_of(messages, "preview_order")
    return [("place_order", {"confirmation_id": bill["confirmation_id"]})]


def add(dish_id: str = "d1", quantity: int = 1) -> Call:
    return ("add_to_cart", {"dish_id": dish_id, "quantity": quantity})


BILL: Call = ("preview_order", {})


def read_events(body: str) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


class GenieChat:
    """One user talking to Genie through the API, like the web app does."""

    def __init__(self, client: AsyncClient, model: FakeModel, user: dict[str, str]) -> None:
        self.client = client
        self.model = model
        self.user = user
        self.id = ""

    async def say(self, text: str, *steps: Step, **options: Any) -> list[dict[str, Any]]:
        """Send a message that the model answers with these steps, and return the events."""
        self.model.steps = list(steps)
        response = await self.send(text, **options)
        assert response.status_code == 200, response.text
        return read_events(response.text)

    async def send(self, text: str, **options: Any):
        return await self.client.post(
            f"/api/genie/chats/{self.id}/messages",
            json={"text": text, **options},
            headers=self.user,
        )

    async def press(self, confirmation_id: str):
        return await self.client.post(
            f"/api/genie/chats/{self.id}/orders",
            json={"confirmation_id": confirmation_id},
            headers=self.user,
        )

    async def saved(self) -> dict[str, Any]:
        return (await self.client.get("/api/genie/chat", headers=self.user)).json()

    async def orders(self) -> list[dict[str, Any]]:
        return (await self.client.get("/api/orders", headers=self.user)).json()

    async def refusal(self) -> str:
        """The last thing a tool refused, as the model saw it."""
        messages, _ = self.model.requests[-1]
        [part] = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)][-1:]
        assert part.outcome == "failed", part
        return part.content


OpenChat = Callable[..., Any]


@pytest.fixture
def model(monkeypatch) -> FakeModel:
    fake = FakeModel()
    built = FunctionModel(stream_function=fake.stream, model_name="fake")
    monkeypatch.setattr(llm, "build_model", lambda: built)
    return fake


@pytest.fixture
async def mcp_app(connection, monkeypatch) -> AsyncIterator[None]:
    """A running MCP server on the test database. Normally the app's lifespan starts it."""
    monkeypatch.setattr(db, "SessionLocal", lambda: open_session(connection))
    endpoint, ready, finished = McpEndpoint(), asyncio.Event(), asyncio.Event()

    async def serve() -> None:
        async with endpoint.run():
            ready.set()
            await finished.wait()

    server = asyncio.create_task(serve())
    await ready.wait()
    original, api.state.mcp_app = api.state.mcp_app, endpoint
    yield
    api.state.mcp_app = original
    finished.set()
    await server


@pytest.fixture
def open_chat(client, model, mcp_app) -> OpenChat:
    async def open_(**profile) -> GenieChat:
        chat = GenieChat(client, model, await new_user(client, **profile))
        response = await client.post("/api/genie/chats", headers=chat.user)
        assert response.status_code == 201, response.text
        chat.id = response.json()["id"]
        return chat

    return open_


def last_prompt(messages: Sequence[ModelMessage]) -> str:
    return next(
        part.content
        for message in reversed(messages)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    )
