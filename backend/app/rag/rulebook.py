"""Search in the rulebook.

Search is hybrid: meaning (dense vectors) and exact words (BM25), merged by rank.
It works for questions in English and in Arabic.
"""

import json
from functools import cache

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from ..config import settings
from ..tracing import recorder


@cache
def rules() -> dict[str, dict]:
    return {r["id"]: r for r in json.loads((settings().data_dir / "rules.json").read_text())}


@cache
def client() -> QdrantClient:
    return QdrantClient(url=settings().qdrant_url, timeout=30)


@cache
def dense() -> TextEmbedding:
    return TextEmbedding(settings().embedding_model, cache_dir=str(settings().state_dir / "models"))


@cache
def sparse() -> SparseTextEmbedding:
    return SparseTextEmbedding("Qdrant/bm25", cache_dir=str(settings().state_dir / "models"))


def build_index() -> int:
    """Create the search index from scratch."""
    name, texts = (
        settings().qdrant_collection,
        [f"{r['title']}. {r['text']}\n{r['title_ar']}. {r['text_ar']}" for r in rules().values()],
    )
    if client().collection_exists(name):
        client().delete_collection(name)
    vectors, words = list(dense().embed(texts)), list(sparse().embed(texts))
    client().create_collection(
        name,
        vectors_config={"meaning": models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE)},
        sparse_vectors_config={"words": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    client().upsert(
        name,
        wait=True,
        points=[
            models.PointStruct(
                id=rule["number"],
                payload={"rule": rule["id"]},
                vector={"meaning": vector.tolist(), "words": models.SparseVector(**word.as_object())},
            )
            for rule, vector, word in zip(rules().values(), vectors, words, strict=True)
        ],
    )
    return len(texts)


def ready() -> bool:
    return client().collection_exists(settings().qdrant_collection)


def search(query: str) -> list[dict]:
    """The best rules for a question."""
    about = {
        "collection": settings().qdrant_collection,
        "search": "hybrid: meaning (dense vectors) and exact words (BM25), 10 candidates each",
        "embedding_model": settings().embedding_model,
        "score": "reciprocal rank fusion: it shows the order, not a percentage",
    }
    with recorder.step("RAG · hybrid search in the rulebook", "retriever", {"query": query}, metadata=about) as seen:
        hits = _hits(query)
        found = [rules()[hit.payload["rule"]] for hit in hits]
        seen.update(
            output={  # one field for each rule: Langfuse shows a list of texts without the scores
                f"{n}. {r['id']}": {"score": round(hit.score, 4), "title": r["title"], "text": r["text"]}
                for n, (hit, r) in enumerate(zip(hits, found, strict=True), 1)
            }
        )
    return found


def _hits(query: str) -> list:
    vector, word = next(iter(dense().embed([query]))).tolist(), next(iter(sparse().query_embed(query)))
    return (
        client()
        .query_points(
            settings().qdrant_collection,
            prefetch=[
                models.Prefetch(query=vector, using="meaning", limit=10),
                models.Prefetch(query=models.SparseVector(**word.as_object()), using="words", limit=10),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=settings().search_results,
        )
        .points
    )
