"""How conversations are saved for the model."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
)

CUT_OFF = "(This reply was cut off here.)"


def finish_messages(
    messages: Sequence[ModelMessage], results: Mapping[str, Any]
) -> list[ModelMessage]:
    """Make a reply that ended early into a history that a model can continue from.

    results has what each finished tool returned. If a reply is stopped just after an order is
    placed, the library may not have recorded that yet, and Genie must not forget it.
    """
    finished: list[ModelMessage] = []
    unanswered: dict[str, ToolCallPart] = {}
    for message in messages:
        if isinstance(message, ModelResponse):
            message = replace(
                message, parts=[p for p in message.parts if not isinstance(p, ThinkingPart)]
            )
            unanswered = {
                part.tool_call_id: part for part in message.parts if isinstance(part, ToolCallPart)
            }
            if message.parts:
                finished.append(message)
            continue
        parts = []
        for part in message.parts:
            if isinstance(part, ToolReturnPart) and part.outcome == "interrupted":
                continue  # added again below, with its real result if it has one
            unanswered.pop(getattr(part, "tool_call_id", ""), None)
            parts.append(part)
        if parts:
            # The instructions are long, and added again to every new request.
            finished.append(replace(message, parts=parts, instructions=None))

    if unanswered:
        _drop_calls(finished, {call_id for call_id in unanswered if call_id not in results})
    if done := [call for call_id, call in unanswered.items() if call_id in results]:
        finished.append(
            ModelRequest(
                [
                    ToolReturnPart(call.tool_name, results[call.tool_call_id], call.tool_call_id)
                    for call in done
                ]
            )
        )
    if not finished or isinstance(finished[-1], ModelRequest):
        finished.append(ModelResponse([TextPart(CUT_OFF)]))
    return finished


def _drop_calls(messages: list[ModelMessage], call_ids: set[str]) -> None:
    """Remove calls that never ran. Their arguments may be cut off, which some models reject."""
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if isinstance(message, ModelResponse):
            parts = [p for p in message.parts if getattr(p, "tool_call_id", None) not in call_ids]
            messages[index : index + 1] = [replace(message, parts=parts)] if parts else []
            return


def dump_messages(messages: Sequence[ModelMessage]) -> list[dict[str, Any]]:
    return ModelMessagesTypeAdapter.dump_python(list(messages), mode="json")


def load_messages(saved: Sequence[dict[str, Any]]) -> list[ModelMessage]:
    return ModelMessagesTypeAdapter.validate_python(saved)
