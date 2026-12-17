"""A fake chat model for tests (TECH-REQUIREMENTS S6).

It never uses the network. You script its replies in advance:

    model = FakeChatModel(responses=[
        tool_call("get_order", order_id="QB-1001"),
        "Your order QB-1001 was delivered.",
    ])

Every list of messages it receives is saved in `model.calls`, so a test can
check what the model saw (or that it was never called: `len(model.calls) == 0`).
It works inside LangChain's `create_agent` because `bind_tools` returns itself.
For the triage bonus, `with_structured_output` returns the objects scripted in
`structured_responses`, in order.
"""

from __future__ import annotations

import uuid
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import Field


def tool_call(name: str, **args: Any) -> AIMessage:
    """Make a scripted AI reply that asks for one tool call."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}", "type": "tool_call"}
        ],
    )


def tool_calls(*calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """Make a scripted AI reply that asks for several tool calls at once."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}", "type": "tool_call"}
            for name, args in calls
        ],
    )


class FakeChatModel(BaseChatModel):
    """A chat model that returns scripted replies and records what it receives."""

    responses: list[Any] = Field(default_factory=list)
    """Scripted replies, used in order: a str or an AIMessage (see tool_call)."""

    structured_responses: list[Any] = Field(default_factory=list)
    """Scripted objects for with_structured_output, used in order."""

    calls: list[list[BaseMessage]] = Field(default_factory=list)
    """Every list of messages the model received, in order."""

    structured_calls: list[Any] = Field(default_factory=list)
    """Every input given to the structured-output runnable."""

    bound_tool_names: list[str] = Field(default_factory=list)
    """Names of the tools given to bind_tools (the last call)."""

    next_index: int = 0
    next_structured_index: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def _next_reply(self) -> AIMessage:
        if self.next_index >= len(self.responses):
            raise IndexError(
                f"FakeChatModel ran out of scripted replies after {len(self.responses)} calls."
            )
        scripted = self.responses[self.next_index]
        self.next_index += 1
        if isinstance(scripted, str):
            return AIMessage(content=scripted, id=f"fake_{uuid.uuid4().hex[:8]}")
        if isinstance(scripted, AIMessage):
            # A fresh copy each time, so middleware never changes the script.
            return scripted.model_copy(
                update={"id": scripted.id or f"fake_{uuid.uuid4().hex[:8]}"}, deep=True
            )
        raise TypeError(f"Scripted reply must be str or AIMessage, not {type(scripted)}")

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=self._next_reply())])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        """Remember the tool names and return the same model (tools are scripted)."""
        names = []
        for item in tools:
            name = getattr(item, "name", None) or getattr(item, "__name__", None)
            if name is None and isinstance(item, dict):
                name = item.get("name") or item.get("function", {}).get("name")
            names.append(str(name))
        self.bound_tool_names = names
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Runnable:
        """Return a runnable that gives back the scripted structured objects."""

        def _reply(model_input: Any) -> Any:
            self.structured_calls.append(model_input)
            if self.next_structured_index >= len(self.structured_responses):
                raise IndexError("FakeChatModel ran out of scripted structured replies.")
            value = self.structured_responses[self.next_structured_index]
            self.next_structured_index += 1
            return value

        return RunnableLambda(_reply)
