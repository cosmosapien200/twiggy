from functools import cache

from openai import AsyncOpenAI
from pydantic import SecretStr
from pydantic_ai.models import Model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider

from app.core.config import settings
from app.core.errors import UnavailableError

MAX_TOKENS = 3000  # thinking counts too
TIMEOUT_SECONDS = 60  # a local model can take this long to start


@cache  # so that connections are reused
def build_model() -> Model:
    """The model from the settings, with the fallback behind it if there is one.

    The fallback only takes over before an answer has started, so nothing is ever done twice.
    """
    if not settings.genie_model_url or not settings.genie_model_name:
        raise UnavailableError("Genie isn't set up here")
    main = _connect(
        "genie",
        settings.genie_model_url,
        settings.genie_model_name,
        settings.genie_model_key,
        settings.genie_model_effort,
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
