"""Settings and the chat model (TECH-REQUIREMENTS S3, S4, S5).

This is the only file in the copilot package that creates a model.
Run `uv run python -m copilot.config` to make one real call and check the key.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pinecone import Pinecone

# Read .env once, when this module is imported. Values already in the
# environment win, so tests can set their own values with monkeypatch.
load_dotenv(override=False)

DEFAULT_STORE_TODAY = "2026-12-21"
DEFAULT_REQUESTS_PER_MINUTE = 6
MAX_RETRIES = 3
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_EMBEDDING_DIM = 768
DEFAULT_PINECONE_INDEX = "quickbasket-help"


def _required_setting(name: str) -> str:
    """Return a setting from the environment, or stop with a clear message."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(
            f"Setting {name} is missing. Copy .env.example to .env and fill in {name}."
        )
    return value


def requests_per_minute() -> int:
    """Return REQUESTS_PER_MINUTE as a positive whole number (default 6)."""
    raw = os.environ.get("REQUESTS_PER_MINUTE", "").strip()
    if not raw:
        return DEFAULT_REQUESTS_PER_MINUTE
    try:
        value = int(raw)
    except ValueError:
        raise SystemExit(
            f"REQUESTS_PER_MINUTE must be a whole number, like 6. It is: {raw!r}"
        ) from None
    if value < 1:
        raise SystemExit("REQUESTS_PER_MINUTE must be 1 or more.")
    return value


def store_today() -> str:
    """Return the store's date (STORE_TODAY) as text, like "2026-12-21"."""
    return os.environ.get("STORE_TODAY", "").strip() or DEFAULT_STORE_TODAY


def get_model() -> BaseChatModel:
    """Make the chat model named in MODEL, with retries and a rate limiter.

    The temperature is not set on purpose: Gemini 3 models keep their default.
    """
    _required_setting("GOOGLE_API_KEY")
    model_name = _required_setting("MODEL")
    rate_limiter = InMemoryRateLimiter(
        requests_per_second=requests_per_minute() / 60,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )
    return init_chat_model(
        model_name,
        max_retries=MAX_RETRIES,
        rate_limiter=rate_limiter,
    )


def embedding_dim() -> int:
    """Return EMBEDDING_DIM as a positive whole number (default 768)."""
    raw = os.environ.get("EMBEDDING_DIM", "").strip()
    if not raw:
        return DEFAULT_EMBEDDING_DIM
    try:
        value = int(raw)
    except ValueError:
        raise SystemExit(
            f"EMBEDDING_DIM must be a whole number, like 768. It is: {raw!r}"
        ) from None
    if value < 1:
        raise SystemExit("EMBEDDING_DIM must be 1 or more.")
    return value


def get_embeddings() -> Embeddings:
    """Create the Gemini embeddings model named in EMBEDDING_MODEL.

    task_type is left unset so LangChain marks documents and queries properly.
    """
    _required_setting("GOOGLE_API_KEY")
    model_name = os.environ.get("EMBEDDING_MODEL", "").strip() or DEFAULT_EMBEDDING_MODEL
    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        output_dimensionality=embedding_dim(),
    )


def get_vector_client() -> Pinecone:
    """Create the Pinecone client from PINECONE_API_KEY."""
    api_key = _required_setting("PINECONE_API_KEY")
    return Pinecone(api_key=api_key)


def _check_rag() -> None:
    """Embed one short phrase and verify Pinecone connectivity (P3)."""
    embeddings = get_embeddings()
    try:
        vector = embeddings.embed_query("QuickBasket delivery")
    except Exception as error:
        raise SystemExit(
            f"The embedding call failed: {type(error).__name__}: {error}"
        ) from None
    print(f"Embedding length: {len(vector)}")

    client = get_vector_client()
    try:
        indexes = client.list_indexes()
    except Exception as error:
        raise SystemExit(
            f"The Pinecone check failed: {type(error).__name__}: {error}"
        ) from None
    index_name = os.environ.get("PINECONE_INDEX", "").strip() or DEFAULT_PINECONE_INDEX
    existing = [idx["name"] for idx in indexes] if indexes else []
    status = "present" if index_name in existing else "not created yet"
    print(f"Pinecone OK (index {index_name}: {status})")


def main(argv: list[str] | None = None) -> None:
    """Check the chat model (default) or embeddings + Pinecone (`rag` argument)."""
    args = sys.argv[1:] if argv is None else argv
    if args == ["rag"]:
        _check_rag()
        return

    model = get_model()
    print(f"Model: {os.environ['MODEL']}")
    try:
        reply = model.invoke("Say hello to QuickBasket staff in one short sentence.")
    except Exception as error:  # show a short message, not a long traceback
        raise SystemExit(
            f"The model call failed: {type(error).__name__}: {error}"
        ) from None
    print(f"Reply: {reply.text}")


if __name__ == "__main__":
    main()
