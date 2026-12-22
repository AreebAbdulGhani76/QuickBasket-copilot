"""Offline unit tests for Feature 4: Help center knowledge base (K1 to K8).

Each test is named after its acceptance criterion in specs/04-knowledge-base/spec.md.
Uses fake_embeddings() and memory_pinecone() only — never calls Gemini or Pinecone Cloud.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from langchain_core.documents import Document

from copilot.knowledge import HelpSearch, build_index, load_help_pages, split_pages
from tests.fakes import fake_embeddings, memory_pinecone

HELP_DIR = Path(__file__).resolve().parent.parent / "data" / "help"


def test_K1a_load_help_pages_loads_all_20_with_title_and_file() -> None:
    pages = load_help_pages(str(HELP_DIR))
    assert len(pages) == 20
    by_file = {page.metadata["file"]: page for page in pages}
    assert by_file["01-about-quickbasket.md"].metadata["title"] == "About QuickBasket"
    assert by_file["07-refund-policy.md"].metadata["title"] == "Refund policy"


def test_K1b_load_help_pages_ignores_non_markdown_files(tmp_path: Path) -> None:
    shutil.copy(HELP_DIR / "01-about-quickbasket.md", tmp_path / "01-about-quickbasket.md")
    (tmp_path / "notes.txt").write_text("Ignore this text file", encoding="utf-8")
    (tmp_path / "extra.json").write_text("{}", encoding="utf-8")

    pages = load_help_pages(str(tmp_path))
    assert len(pages) == 1
    assert pages[0].metadata["file"] == "01-about-quickbasket.md"


def test_K2a_split_pages_splits_headings_and_sets_source() -> None:
    pages = load_help_pages(str(HELP_DIR))
    delivery_page = [p for p in pages if p.metadata["file"] == "03-delivery-times-and-fees.md"]
    chunks = split_pages(delivery_page)

    assert len(chunks) == 3
    assert [c.metadata["heading"] for c in chunks] == [
        "Delivery hours",
        "Delivery fee",
        "Same day and next day",
    ]
    assert [c.metadata["source"] for c in chunks] == [
        "Delivery times and fees › Delivery hours",
        "Delivery times and fees › Delivery fee",
        "Delivery times and fees › Same day and next day",
    ]
    assert all(c.metadata["file"] == "03-delivery-times-and-fees.md" for c in chunks)
    assert all(c.metadata["title"] == "Delivery times and fees" for c in chunks)


def test_K2b_split_pages_keeps_800_char_section_intact() -> None:
    body = "a" * 800
    page = Document(
        page_content=f"# Sample page\n\n## Exact limit\n{body}",
        metadata={"file": "sample.md", "title": "Sample page"},
    )
    chunks = split_pages([page], max_chars=800)

    assert len(chunks) == 1
    assert len(chunks[0].page_content) == 800
    assert chunks[0].metadata["source"] == "Sample page › Exact limit"


def test_K2c_split_pages_splits_over_800_chars_with_overlap() -> None:
    body = ("quickbasket delivery policy item " * 38)[:1200]
    assert len(body) == 1200
    page = Document(
        page_content=f"# Long policy\n\n## Long section\n{body}",
        metadata={"file": "long.md", "title": "Long policy"},
    )
    chunks = split_pages([page], max_chars=800)

    assert len(chunks) >= 2
    assert all(len(c.page_content) <= 800 for c in chunks)
    # Consecutive chunks overlap at the split boundary.
    assert any(word in chunks[1].page_content for word in chunks[0].page_content[-80:].split())
    for chunk in chunks:
        assert chunk.metadata["file"] == "long.md"
        assert chunk.metadata["title"] == "Long policy"
        assert chunk.metadata["heading"] == "Long section"
        assert chunk.metadata["source"] == "Long policy › Long section"


def test_K3a_build_index_and_search_use_same_embedding_dimension() -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))

    stats = client.Index("quickbasket-help").describe_index_stats()
    query_vec = emb.embed_query("How much is delivery?")
    assert stats["dimension"] == len(query_vec) == 64


def test_K4a_build_index_stores_all_chunks_in_pinecone() -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    summary = build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))

    stats = client.Index("quickbasket-help").describe_index_stats()
    assert stats["total_vector_count"] == summary["chunks"] == 53


def test_K5a_build_index_returns_20_pages_and_53_chunks() -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    summary = build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))

    assert summary == {"pages": 20, "chunks": 53}


def test_K5b_rebuild_twice_produces_same_counts_without_duplicates() -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    first = build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    second = build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))

    stats = client.Index("quickbasket-help").describe_index_stats()
    assert first == second == {"pages": 20, "chunks": 53}
    assert stats["total_vector_count"] == 53


def test_K6a_search_returns_top_3_with_source_file_and_descending_score() -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    search = HelpSearch(client, emb, collection="quickbasket-help", min_score=0.6)

    query = (
        "The delivery fee is Rs 150 per order. "
        "Delivery is free when the items in your order cost Rs 5,000 or more."
    )
    res = search.search(query)

    assert res["found"] is True
    assert res["error"] is None
    assert 1 <= len(res["results"]) <= 3
    scores = [item["score"] for item in res["results"]]
    assert scores == sorted(scores, reverse=True)
    top = res["results"][0]
    assert top["file"] == "03-delivery-times-and-fees.md"
    assert top["source"] == "Delivery times and fees › Delivery fee"
    assert "Rs 150" in top["text"]
    assert top["score"] == pytest.approx(1.0)


def test_K6b_search_finds_roman_urdu_and_fresh_milk_pages() -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    search = HelpSearch(client, emb, collection="quickbasket-help", min_score=0.6)

    urdu_res = search.search(
        "Fresh cheezain usi din aati hain agar aap 5 baje se pehle order karein. "
        "Baaqi cheezain agle din."
    )
    assert urdu_res["found"] is True
    assert urdu_res["results"][0]["file"] == "19-aam-sawalat.md"
    assert urdu_res["results"][0]["source"] == "Aam sawalat (FAQ in Roman Urdu) › Delivery kab hogi?"

    milk_res = search.search(
        "Check the expiry date when your order arrives. "
        "If milk or yogurt is spoiled or expired, ask for a refund within 1 day of delivery."
    )
    assert milk_res["found"] is True
    assert milk_res["results"][0]["file"] == "09-fresh-food-quality.md"
    assert milk_res["results"][0]["source"] == "Fresh food quality › Milk and yogurt"


class _ScoredIndex:
    """Stub index returning fixed matches to test exact score cutoff boundaries."""

    def __init__(self, score: float) -> None:
        self._score = score

    def query(self, **kwargs: Any) -> dict[str, Any]:
        return {
            "matches": [
                {
                    "id": "07-refund-policy.md#0",
                    "score": self._score,
                    "metadata": {
                        "text": "Only delivered orders can get a refund.",
                        "source": "Refund policy › Who can get a refund",
                        "file": "07-refund-policy.md",
                    },
                }
            ]
        }


class _ScoredClient:
    def __init__(self, score: float) -> None:
        self._index = _ScoredIndex(score)

    def Index(self, name: str) -> _ScoredIndex:
        return self._index


def test_K7a_search_accepts_result_at_min_score_cutoff() -> None:
    search = HelpSearch(_ScoredClient(0.60), fake_embeddings(), min_score=0.6)
    res = search.search("refund policy")

    assert res["found"] is True
    assert res["error"] is None
    assert len(res["results"]) == 1
    assert res["results"][0]["score"] == pytest.approx(0.60)


def test_K7b_search_returns_not_found_below_min_score() -> None:
    boundary_search = HelpSearch(_ScoredClient(0.59), fake_embeddings(), min_score=0.6)
    boundary_res = boundary_search.search("refund policy")
    assert boundary_res == {"found": False, "results": [], "error": None}

    emb = fake_embeddings()
    client = memory_pinecone()
    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    search = HelpSearch(client, emb, collection="quickbasket-help", min_score=0.6)
    unrelated = search.search("Do you have a shop in Lahore?")
    assert unrelated == {"found": False, "results": [], "error": None}


def test_K8a_search_returns_clear_error_when_pinecone_fails() -> None:
    class _BrokenIndex:
        def query(self, **kwargs: Any) -> dict[str, Any]:
            raise ConnectionError("Pinecone unreachable")

    class _BrokenClient:
        def Index(self, name: str) -> _BrokenIndex:
            return _BrokenIndex()

    search = HelpSearch(_BrokenClient(), fake_embeddings(), min_score=0.6)
    res = search.search("What is the refund policy?")

    assert res["found"] is False
    assert res["results"] == []
    assert res["error"] is not None
    assert "Pinecone unreachable" in res["error"]


def test_K8b_search_handles_empty_query_and_empty_folder(tmp_path: Path) -> None:
    emb = fake_embeddings()
    client = memory_pinecone()
    empty_summary = build_index(client, emb, collection="empty-help", folder=str(tmp_path))
    assert empty_summary == {"pages": 0, "chunks": 0}

    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    search = HelpSearch(client, emb, collection="quickbasket-help", min_score=0.6)
    assert search.search("   ") == {"found": False, "results": [], "error": None}

    # Preamble-only page without ## headings stays preserved as one chunk.
    preamble_page = Document(
        page_content="# Quick note\n\nDelivery is across Karachi only.",
        metadata={"file": "note.md", "title": "Quick note"},
    )
    chunks = split_pages([preamble_page])
    assert len(chunks) == 1
    assert chunks[0].metadata["source"] == "Quick note"

    # 20-customer-reviews.md is loaded/split strictly as text data.
    reviews = [p for p in load_help_pages(str(HELP_DIR)) if p.metadata["file"] == "20-customer-reviews.md"]
    review_chunks = split_pages(reviews)
    assert len(review_chunks) == 3
