"""Help center knowledge base: loading, chunking, indexing, and search (K1 to K8)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

DEFAULT_HELP_DIR = "data/help"
DEFAULT_COLLECTION = "quickbasket_help"
DEFAULT_NAMESPACE = "help"
DEFAULT_MAX_CHARS = 800
DEFAULT_MIN_SCORE = 0.6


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


def build_index(
    client: Any,
    embeddings: Embeddings,
    collection: str = DEFAULT_COLLECTION,
    folder: str = DEFAULT_HELP_DIR,
    namespace: str = DEFAULT_NAMESPACE,
) -> dict[str, int]:
    """Build or rebuild the Pinecone help index from folder (Task 3)."""
    raise NotImplementedError("Implemented in Task 3.")


class HelpSearch:
    """Semantic search over the QuickBasket help center (Task 4)."""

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
        """Return top 3 matching chunks above min_score, or not-found/error (Task 4)."""
        raise NotImplementedError("Implemented in Task 4.")
