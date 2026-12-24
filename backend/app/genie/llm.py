import asyncio
import random
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from functools import cache
from typing import Any

from openai import AsyncOpenAI
from pydantic import SecretStr
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRateLimitError
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.settings import ModelSettings

from app.core.config import settings
from app.core.errors import UnavailableError
from app.genie.schemas import ThinkingEvent
from app.genie.turn import Turn

MAX_TOKENS = 3000  # thinking counts too
TIMEOUT_SECONDS = 60  # a local model can take this long to start
MAX_WAIT_SECONDS = 20  # for a rate limit, in one whole reply


@cache  # so that connections are reused
def build_model() -> Model:
    """The model from the settings, with the fallback behind it if there is one.

    The fallback only takes over before an answer has started, so nothing is ever done twice.
    """
    if not settings.genie_model_url or not settings.genie_model_name:
        raise UnavailableError("Genie isn't set up here")
    main = PatientModel(
        _connect(
            "genie",
            settings.genie_model_url,
            settings.genie_model_name,
            settings.genie_model_key,
            settings.genie_model_effort,
        )
    )
    if not settings.genie_fallback_url or not settings.genie_fallback_name:
        return main
    fallback = _connect(
        "genie-fallback",
        settings.genie_fallback_url,
        settings.genie_fallback_name,
        settings.genie_fallback_key,
        settings.genie_fallback_effort,
    )
    return FallbackModel(main, fallback)


class PatientModel(WrapperModel):
    """Waits and tries again when the service says there are too many requests.

    Sarvam's limit is for the whole site and frees up every second, so a short wait is usually
    enough. After MAX_WAIT_SECONDS the error goes on, and the fallback takes over.
    """

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        turn: Turn | None = run_context.deps if run_context else None
        delay = 1.0
        async with AsyncExitStack() as stack:
            while True:
                try:
                    response = await stack.enter_async_context(
                        self.wrapped.request_stream(
                            messages, model_settings, model_request_parameters, run_context
                        )
                    )
                    break
                except ModelRateLimitError:
                    # Not all at the same moment, or the waiting replies would collide again.
                    wait = delay * random.uniform(0.75, 1.25)
                    if turn is None or turn.waited_seconds + wait > MAX_WAIT_SECONDS:
                        raise
                    turn.send(ThinkingEvent(busy=True))
                    turn.waited_seconds += wait
                    await asyncio.sleep(wait)
                    delay *= 2
            yield response


def is_rate_limit(error: BaseException) -> bool:
    """Whether any of the models failed because there were too many requests."""
    if isinstance(error, BaseExceptionGroup):
        return any(is_rate_limit(one) for one in error.exceptions)
    return isinstance(error, ModelRateLimitError)


def _connect(
    provider: str, url: str, name: str, key: SecretStr | None, effort: str | None
) -> Model:
    # The SDK insists on a key, and a local model needs none.
    secret = key.get_secret_value() if key else ""
    client = AsyncOpenAI(
        base_url=url, api_key=secret or "none", max_retries=1, timeout=TIMEOUT_SECONDS
    )
    options = OpenAIChatModelSettings(max_tokens=MAX_TOKENS)
    if effort:
        options["extra_body"] = {"reasoning_effort": effort}
    return OpenAIChatModel(
        name,
        provider=OpenAICompatibleProvider(provider, openai_client=client),
        settings=options,
    )
