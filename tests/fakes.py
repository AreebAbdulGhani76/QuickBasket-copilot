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

import math
import uuid
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding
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


ScriptedChatModel = FakeChatModel


def fake_embeddings(size: int = 64) -> DeterministicFakeEmbedding:
    """Return LangChain's offline deterministic fake embedding model (P4)."""
    return DeterministicFakeEmbedding(size=size)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length float vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector dimensions do not match: {len(a)} != {len(b)}")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


@dataclass
class InMemoryPineconeIndex:
    """Minimal in-memory Pinecone Index fake supporting upsert, query, and delete."""

    name: str
    dimension: int
    namespaces: dict[str, dict[str, tuple[list[float], dict[str, Any]]]] = field(
        default_factory=dict
    )

    def upsert(
        self,
        vectors: list[dict[str, Any] | tuple[str, list[float], dict[str, Any]]],
        namespace: str = "",
    ) -> dict[str, int]:
        """Store or overwrite vectors in the given namespace."""
        ns = self.namespaces.setdefault(namespace, {})
        count = 0
        for item in vectors:
            if isinstance(item, dict):
                vid = str(item["id"])
                values = [float(x) for x in item["values"]]
                metadata = dict(item.get("metadata") or {})
            else:
                vid = str(item[0])
                values = [float(x) for x in item[1]]
                metadata = dict(item[2]) if len(item) > 2 and item[2] else {}
            if len(values) != self.dimension:
                raise ValueError(
                    f"Vector dimension {len(values)} does not match index dimension {self.dimension}"
                )
            ns[vid] = (values, metadata)
            count += 1
        return {"upserted_count": count}

    def query(
        self,
        vector: list[float],
        top_k: int = 3,
        namespace: str = "",
        include_metadata: bool = True,
    ) -> dict[str, Any]:
        """Return the top_k highest cosine-similarity matches in the namespace."""
        ns = self.namespaces.get(namespace, {})
        scored: list[tuple[float, str, dict[str, Any]]] = []
        for vid, (stored_vec, metadata) in ns.items():
            score = _cosine_similarity([float(x) for x in vector], stored_vec)
            scored.append((score, vid, metadata))
        scored.sort(key=lambda item: item[0], reverse=True)
        matches = []
        for score, vid, metadata in scored[:top_k]:
            match: dict[str, Any] = {"id": vid, "score": score}
            if include_metadata:
                match["metadata"] = dict(metadata)
            matches.append(match)
        return {"matches": matches, "namespace": namespace}

    def delete(self, delete_all: bool = False, namespace: str = "", ids: list[str] | None = None) -> None:
        """Delete all vectors in a namespace or specific IDs."""
        ns = self.namespaces.get(namespace)
        if not ns:
            return
        if delete_all:
            ns.clear()
        elif ids:
            for vid in ids:
                ns.pop(vid, None)

    def describe_index_stats(self) -> dict[str, Any]:
        """Return vector counts per namespace."""
        return {
            "dimension": self.dimension,
            "namespaces": {ns: {"vector_count": len(items)} for ns, items in self.namespaces.items()},
            "total_vector_count": sum(len(items) for items in self.namespaces.values()),
        }


@dataclass
class InMemoryPineconeClient:
    """In-memory stand-in for pinecone.Pinecone in offline unit tests."""

    indexes: dict[str, InMemoryPineconeIndex] = field(default_factory=dict)

    def list_indexes(self) -> list[dict[str, Any]]:
        """Return metadata dicts for all created in-memory indexes."""
        return [
            {"name": idx.name, "dimension": idx.dimension}
            for idx in self.indexes.values()
        ]

    def has_index(self, name: str) -> bool:
        """Return True if an index with this name exists."""
        return name in self.indexes

    def create_index(self, name: str, dimension: int, **kwargs: Any) -> InMemoryPineconeIndex:
        """Create an in-memory index with the given vector dimension."""
        if name in self.indexes:
            raise ValueError(f"Index {name!r} already exists.")
        idx = InMemoryPineconeIndex(name=name, dimension=dimension)
        self.indexes[name] = idx
        return idx

    def delete_index(self, name: str) -> None:
        """Delete an in-memory index if it exists."""
        self.indexes.pop(name, None)

    def Index(self, name: str) -> InMemoryPineconeIndex:
        """Return the named in-memory index, or raise KeyError if missing."""
        if name not in self.indexes:
            raise KeyError(f"Index {name!r} does not exist.")
        return self.indexes[name]


def memory_pinecone() -> InMemoryPineconeClient:
    """Return an offline in-memory Pinecone client fake for unit tests (P4)."""
    return InMemoryPineconeClient()
