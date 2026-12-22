"""Help center knowledge base: loading, chunking, indexing, and search (K1 to K8)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from pinecone import ServerlessSpec

DEFAULT_HELP_DIR = "data/help"
DEFAULT_COLLECTION = "quickbasket_help"
DEFAULT_NAMESPACE = "help"
DEFAULT_PINECONE_CLOUD = "aws"
DEFAULT_PINECONE_REGION = "us-east-1"
DEFAULT_MAX_CHARS = 800
DEFAULT_MIN_SCORE = 0.6
DEFAULT_TOP_K = 3
UPSERT_BATCH_SIZE = 100


def _extract_title(text: str, fallback: str) -> str:
    """Return the first `# ` Markdown title from text, or fallback."""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("##"):
            title = stripped[2:].strip()
            if title:
                return title
    return fallback


def _strip_title_line(text: str) -> str:
    """Remove the first `# ` title line so it does not create a title-only chunk."""
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("##"):
            remaining = lines[:idx] + lines[idx + 1 :]
            return "\n".join(remaining).strip()
    return text.strip()


def load_help_pages(folder: str = DEFAULT_HELP_DIR) -> list[Document]:
    """Load all `.md` help pages from folder as LangChain Documents (K1)."""
    help_dir = Path(folder)
    if not help_dir.exists():
        return []

    pages: list[Document] = []
    for path in sorted(help_dir.glob("*.md")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        title = _extract_title(text, fallback=path.stem)
        pages.append(
            Document(
                page_content=text,
                metadata={"file": path.name, "title": title},
            )
        )
    return pages


def split_pages(pages: list[Document], max_chars: int = DEFAULT_MAX_CHARS) -> list[Document]:
    """Split help pages on `##` headings, then by max_chars with small overlap (K2)."""
    if max_chars < 1:
        raise ValueError("max_chars must be 1 or more.")

    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("##", "heading")],
        strip_headers=True,
    )
    overlap = min(100, max(0, max_chars // 8))
    size_splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_chars,
        chunk_overlap=overlap,
    )

    chunks: list[Document] = []
    for page in pages:
        file_name = str(page.metadata.get("file", ""))
        title = str(page.metadata.get("title") or _extract_title(page.page_content, file_name))
        body = _strip_title_line(page.page_content)
        if not body:
            continue

        for section in header_splitter.split_text(body):
            content = section.page_content.strip()
            if not content:
                continue
            heading = str(section.metadata.get("heading", "")).strip()
            source = f"{title} \u203a {heading}" if heading else title
            base_meta = {
                "file": file_name,
                "title": title,
                "heading": heading,
                "source": source,
            }
            if len(content) <= max_chars:
                chunks.append(Document(page_content=content, metadata=base_meta))
            else:
                for piece in size_splitter.split_text(content):
                    piece_text = piece.strip()
                    if piece_text:
                        chunks.append(Document(page_content=piece_text, metadata=dict(base_meta)))
    return chunks


def _serverless_spec() -> ServerlessSpec:
    """Build Pinecone ServerlessSpec from environment settings."""
    cloud = os.environ.get("PINECONE_CLOUD", "").strip() or DEFAULT_PINECONE_CLOUD
    region = os.environ.get("PINECONE_REGION", "").strip() or DEFAULT_PINECONE_REGION
    return ServerlessSpec(cloud=cloud, region=region)


def _index_dimension(client: Any, name: str) -> int | None:
    """Return existing index dimension, or None if unavailable."""
    if hasattr(client, "describe_index"):
        info = client.describe_index(name)
        dim = info["dimension"] if isinstance(info, dict) else getattr(info, "dimension", None)
        return int(dim) if dim is not None else None
    stats = client.Index(name).describe_index_stats()
    dim = stats.get("dimension")
    return int(dim) if dim is not None else None


def _wait_until_ready(client: Any, name: str, timeout_seconds: float = 60.0) -> None:
    """Wait for a newly created Pinecone index to report ready."""
    if not hasattr(client, "describe_index"):
        return
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        info = client.describe_index(name)
        status = info.get("status") if isinstance(info, dict) else getattr(info, "status", None)
        ready = status.get("ready") if isinstance(status, dict) else getattr(status, "ready", False)
        if ready:
            return
        time.sleep(1.0)


def _ensure_index(client: Any, name: str, dimension: int) -> Any:
    """Ensure a cosine Pinecone index of the given dimension exists and return it."""
    if client.has_index(name):
        existing_dim = _index_dimension(client, name)
        if existing_dim is not None and existing_dim != dimension:
            client.delete_index(name)
            client.create_index(
                name=name,
                dimension=dimension,
                metric="cosine",
                spec=_serverless_spec(),
            )
            _wait_until_ready(client, name)
    else:
        client.create_index(
            name=name,
            dimension=dimension,
            metric="cosine",
            spec=_serverless_spec(),
        )
        _wait_until_ready(client, name)
    return client.Index(name)


def _clear_namespace(index: Any, namespace: str) -> None:
    """Delete all existing vectors in the target namespace if it exists."""
    stats = index.describe_index_stats()
    namespaces = stats.get("namespaces") or {}
    if namespace not in namespaces:
        return
    try:
        index.delete(delete_all=True, namespace=namespace)
    except Exception as error:
        if "not found" not in str(error).lower():
            raise


def _make_vectors(chunks: list[Document], vectors: list[list[float]]) -> list[dict[str, Any]]:
    """Pair each chunk Document with its embedding vector for Pinecone upsert."""
    records: list[dict[str, Any]] = []
    for idx, (chunk, vec) in enumerate(zip(chunks, vectors)):
        file_name = str(chunk.metadata.get("file", "chunk"))
        records.append(
            {
                "id": f"{file_name}#{idx}",
                "values": [float(x) for x in vec],
                "metadata": {
                    "text": chunk.page_content,
                    "file": file_name,
                    "title": str(chunk.metadata.get("title", "")),
                    "heading": str(chunk.metadata.get("heading", "")),
                    "source": str(chunk.metadata.get("source", "")),
                },
            }
        )
    return records


def build_index(
    client: Any,
    embeddings: Embeddings,
    collection: str = DEFAULT_COLLECTION,
    folder: str = DEFAULT_HELP_DIR,
    namespace: str = DEFAULT_NAMESPACE,
) -> dict[str, int]:
    """Rebuild the Pinecone help index from Markdown pages in folder (K3, K4, K5)."""
    pages = load_help_pages(folder)
    chunks = split_pages(pages)
    if chunks:
        vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])
        dimension = len(vectors[0])
    else:
        vectors = []
        dimension = len(embeddings.embed_query("dimension probe"))

    index = _ensure_index(client, collection, dimension)
    _clear_namespace(index, namespace)

    records = _make_vectors(chunks, vectors)
    for start in range(0, len(records), UPSERT_BATCH_SIZE):
        index.upsert(vectors=records[start : start + UPSERT_BATCH_SIZE], namespace=namespace)

    return {"pages": len(pages), "chunks": len(chunks)}


def _extract_matches(response: Any) -> list[dict[str, Any]]:
    """Normalize Pinecone dict or QueryResponse matches into result dicts."""
    raw_matches = response.get("matches", []) if isinstance(response, dict) else getattr(response, "matches", [])
    results: list[dict[str, Any]] = []
    for match in raw_matches or []:
        if isinstance(match, dict):
            score = float(match.get("score", 0.0))
            meta = match.get("metadata") or {}
        else:
            score = float(getattr(match, "score", 0.0))
            meta = getattr(match, "metadata", None) or {}
        results.append(
            {
                "text": str(meta.get("text", "")),
                "source": str(meta.get("source", "")),
                "file": str(meta.get("file", "")),
                "score": score,
            }
        )
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:DEFAULT_TOP_K]


class HelpSearch:
    """Semantic search over the QuickBasket help center (K6, K7, K8)."""

    def __init__(
        self,
        client: Any,
        embeddings: Embeddings,
        collection: str = DEFAULT_COLLECTION,
        min_score: float = DEFAULT_MIN_SCORE,
        namespace: str = DEFAULT_NAMESPACE,
    ) -> None:
        self.client = client
        self.embeddings = embeddings
        self.collection = collection
        self.min_score = min_score
        self.namespace = namespace

    def search(self, query: str) -> dict[str, Any]:
        """Return up to 3 matching chunks above min_score, or not-found/error."""
        if not query or not query.strip():
            return {"found": False, "results": [], "error": None}

        try:
            vector = self.embeddings.embed_query(query)
            response = self.client.Index(self.collection).query(
                vector=[float(x) for x in vector],
                top_k=DEFAULT_TOP_K,
                namespace=self.namespace,
                include_metadata=True,
            )
            results = _extract_matches(response)
        except Exception as error:
            return {
                "found": False,
                "results": [],
                "error": f"{type(error).__name__}: {error}",
            }

        if not results or results[0]["score"] < self.min_score:
            return {"found": False, "results": [], "error": None}

        return {"found": True, "results": results, "error": None}
