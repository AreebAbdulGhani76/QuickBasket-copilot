# Plan: Help center knowledge base

- Spec: specs/04-knowledge-base/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build a standalone RAG knowledge base module (`copilot/knowledge.py`) using LangChain text splitters (`MarkdownHeaderTextSplitter` + `RecursiveCharacterTextSplitter`), `GoogleGenerativeAIEmbeddings` (via `config.get_embeddings()`), and Pinecone (via `config.get_vector_client()`, adapted from Qdrant per lead instruction). Pages in `data/help/` are loaded into `Document`s, split by `##` headings and then into `<= 800`-character chunks with small overlap, and indexed into Pinecone idempotently (clearing the namespace before upserting). `HelpSearch.search(query)` embeds the query with the same embedding model, fetches top 3 matches from Pinecone, applies the `min_score` cutoff (`0.6` default), and catches any client/embedding exceptions cleanly without crashing. `copilot/cli.py` adds the `rebuild-index` subcommand. Tests come first in `tests/test_knowledge.py`, using `fake_embeddings()` and `memory_pinecone()` offline.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/knowledge.py` | new | `load_help_pages`, `split_pages`, `build_index`, `HelpSearch` (K1 to K8) |
| `copilot/cli.py` | changed | Add `rebuild-index` (K5) and `search` manual check command |
| `tests/test_knowledge.py` | new | Offline unit tests for every K1–K8 acceptance criterion and edge case |
| `scripts/try_knowledge.py` | new | Optional manual check script for "Try it" queries against live Pinecone |

## 3. Data
Help page `Document` loaded by `load_help_pages`:
```python
Document(
    page_content="## Delivery hours\nWe deliver from 9:00 AM to 9:00 PM...",
    metadata={"file": "03-delivery-times-and-fees.md", "title": "Delivery times and fees"},
)
```
Chunk `Document` returned by `split_pages`:
```python
Document(
    page_content="The delivery fee is Rs 150 per order. Delivery is free when the items in your order cost Rs 5,000 or more.",
    metadata={
        "file": "03-delivery-times-and-fees.md",
        "title": "Delivery times and fees",
        "heading": "Delivery fee",
        "source": "Delivery times and fees › Delivery fee",
    },
)
```
Pinecone vector record upserted in `build_index` (stored in index `collection`, namespace `"help"` by default):
```python
{
    "id": "03-delivery-times-and-fees.md#1",
    "values": [0.012, ...],  # length == len(embeddings.embed_query("probe"))
    "metadata": {
        "text": chunk.page_content,
        "file": "03-delivery-times-and-fees.md",
        "title": "Delivery times and fees",
        "heading": "Delivery fee",
        "source": "Delivery times and fees › Delivery fee",
    },
}
```
Search response returned by `HelpSearch.search`:
```python
{
    "found": True,
    "results": [
        {
            "text": "The delivery fee is Rs 150 per order...",
            "source": "Delivery times and fees › Delivery fee",
            "file": "03-delivery-times-and-fees.md",
            "score": 0.94,
        }
    ],
    "error": None,
}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_help_pages(folder="data/help")` | path to folder of `.md` files | sorted `list[Document]`, one per `.md` file, with `metadata={"file", "title"}` (title from first `# ` heading, fallback to filename stem) | K1 |
| `split_pages(pages, max_chars=800)` | `pages: list[Document]`, `max_chars: int = 800` | `list[Document]` split on `## ` via `MarkdownHeaderTextSplitter`, then via `RecursiveCharacterTextSplitter(chunk_size=max_chars, chunk_overlap=min(100, max_chars // 8))` if > `max_chars`; keeps `file`, `title`, `heading`, `source="Title › Heading"` (or `"Title"` if no heading) | K2 |
| `build_index(client, embeddings, collection="quickbasket_help", folder="data/help", namespace="help")` | Pinecone client, `Embeddings`, index name, folder, namespace | `{"pages": int, "chunks": int}`; embeds all chunks via `embeddings.embed_documents`, ensures index exists with matching dimension (creates with ServerlessSpec from env `PINECONE_CLOUD`/`PINECONE_REGION` if missing), clears namespace (`delete(delete_all=True, namespace=namespace)`), upserts all vectors in batches | K3, K4, K5 |
| `HelpSearch(client, embeddings, collection="quickbasket_help", min_score=0.6, namespace="help")` | Pinecone client, `Embeddings`, index name, cutoff, namespace | search helper storing settings without globals | K3, K4, K6, K7, K8 |
| `HelpSearch.search(query)` | `query: str` | `{"found": bool, "results": list[dict], "error": str | None}`; empty query -> `found=False, results=[], error=None`; queries `top_k=3` with `include_metadata=True`, sorts descending by score; if best score `< min_score` -> `found=False, results=[]`; catches any exception -> `found=False, results=[], error=f"{type(err).__name__}: {err}"` | K6, K7, K8 |
| `cli.main` (`rebuild-index` command) | CLI subcommand `rebuild-index` | prints `"Indexed {pages} pages ({chunks} chunks) into {index}."` using `get_vector_client()` and `get_embeddings()` | K5 |

## 5. Screens
None (this feature is backend/CLI only; web chat comes in Feature 7). Staff/developers run:
- `uv run python -m copilot.cli rebuild-index` (or `.venv\Scripts\python.exe -m copilot.cli rebuild-index`) to build/refresh the Pinecone index and see page + chunk counts.

## 6. Test plan
All tests live in `tests/test_knowledge.py`, run completely offline with `fake_embeddings()` and `memory_pinecone()`, and never call Gemini or Pinecone Cloud.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_K1a_load_help_pages_loads_all_20_with_title_and_file` | K1-a | `tests/test_knowledge.py` |
| `test_K1b_load_help_pages_ignores_non_markdown_files` | K1-b | `tests/test_knowledge.py` |
| `test_K2a_split_pages_splits_headings_and_sets_source` | K2-a | `tests/test_knowledge.py` |
| `test_K2b_split_pages_keeps_800_char_section_intact` | K2-b | `tests/test_knowledge.py` |
| `test_K2c_split_pages_splits_over_800_chars_with_overlap` | K2-c | `tests/test_knowledge.py` |
| `test_K3a_build_index_and_search_use_same_embedding_dimension` | K3-a | `tests/test_knowledge.py` |
| `test_K4a_build_index_stores_all_chunks_in_pinecone` | K4-a | `tests/test_knowledge.py` |
| `test_K5a_build_index_returns_20_pages_and_53_chunks` | K5-a | `tests/test_knowledge.py` |
| `test_K5b_rebuild_twice_produces_same_counts_without_duplicates` | K5-b | `tests/test_knowledge.py` |
| `test_K6a_search_returns_top_3_with_source_file_and_descending_score` | K6-a | `tests/test_knowledge.py` |
| `test_K6b_search_finds_roman_urdu_and_fresh_milk_pages` | K6-b | `tests/test_knowledge.py` |
| `test_K7a_search_accepts_result_at_min_score_cutoff` | K7-a | `tests/test_knowledge.py` |
| `test_K7b_search_returns_not_found_below_min_score` | K7-b | `tests/test_knowledge.py` |
| `test_K8a_search_returns_clear_error_when_pinecone_fails` | K8-a | `tests/test_knowledge.py` |
| `test_K8b_search_handles_empty_query_and_empty_folder` | Edge cases (empty query, empty folder, no-`##` preamble, `20-customer-reviews.md` data-only) | `tests/test_knowledge.py` |

## 7. Risks
- **Pinecone index creation delay & free-tier limits:** Creating a brand-new serverless index on Pinecone Cloud can take a few seconds to become ready. `build_index` will avoid recreating an existing index if its dimension already matches (clearing the namespace instead), and wait briefly if a brand-new index is initializing.
- **DeterministicFakeEmbedding score behavior:** `DeterministicFakeEmbedding` assigns unrelated vectors to paraphrased text vs exact text; tests will use exact/sub-phrase text for positive matches and unrelated text or controlled fake scores for `K7` boundary assertions (`0.60` vs `0.59`).
- **Large overlap edge case (`max_chars` small):** If a caller passes a small `max_chars` in tests or custom calls, fixed `chunk_overlap=100` would fail in `RecursiveCharacterTextSplitter`; computing `min(100, max(0, max_chars // 8))` prevents splitter errors.
