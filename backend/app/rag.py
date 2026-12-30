"""Search in the Saudi procurement laws.

Two laws are in the index, because both matter right now. Royal Decree M/76
(clause 3) says tenders published while the 2019 law was in force stay under it.
So every search is limited to the law that applies to the tender's date.

Search is hybrid: meaning (dense vectors) and exact words (BM25), merged by rank.
"""

import json
import re
import uuid
from datetime import date
from functools import cache

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from .config import settings


def regime_for(published: date) -> str:
    return "2026" if published >= settings().law_2026_start else "2019"


@cache
def articles() -> dict[str, dict]:
    return {a["id"]: a for a in json.loads((settings().data_dir / "regulations.json").read_text())}


@cache
def client() -> QdrantClient:
    return QdrantClient(url=settings().qdrant_url, timeout=30)


@cache
def dense() -> TextEmbedding:
    return TextEmbedding(settings().embedding_model, cache_dir=str(settings().state_dir / "models"))


@cache
def sparse() -> SparseTextEmbedding:
    return SparseTextEmbedding("Qdrant/bm25", cache_dir=str(settings().state_dir / "models"), language="arabic")


def plain(text: str) -> str:
    """Remove Arabic vowel marks and unify letter forms, so word search matches."""
    text = re.sub("[\u064b-\u0652\u0640]", "", text)
    return text.translate(str.maketrans("أإآىة", "ااايه"))


def pieces(text: str) -> list[str]:
    """Split a long article at line breaks into parts of about CHUNK_SIZE letters."""
    parts, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) > settings().chunk_size:
            parts.append(current)
            current = ""
        current = f"{current}\n{line}".strip()
    return [*parts, current] if current else parts


def build_index() -> int:
    """Create the collection from scratch. Ids are fixed, so repeating it adds nothing twice."""
    name, passages = settings().qdrant_collection, []
    for article in articles().values():
        for n, part in enumerate(pieces(article["text"])):
            passages.append((article, n, f"{article['name_ar']} {part}"))
        if article["text_en"]:
            for n, part in enumerate(pieces(article["text_en"].replace(". ", ".\n"))):
                passages.append((article, 1000 + n, f"{article['name']} {part}"))
    if client().collection_exists(name):
        client().delete_collection(name)
    vectors = list(dense().embed([p[2] for p in passages], batch_size=16))
    words = list(sparse().embed([plain(p[2]) for p in passages]))
    client().create_collection(
        name,
        vectors_config={"meaning": models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE)},
        sparse_vectors_config={"words": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    client().create_payload_index(name, "regime", models.PayloadSchemaType.KEYWORD)
    client().upload_points(name, [
        models.PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{article['id']}#{n}")),
            vector={"meaning": vector.tolist(), "words": models.SparseVector(**word.as_object())},
            payload={"article": article["id"], "regime": article["regime"]},
        )
        for (article, n, _), vector, word in zip(passages, vectors, words)
    ], wait=True)
    return len(passages)


def count() -> int:
    name = settings().qdrant_collection
    return client().count(name).count if client().collection_exists(name) else 0


def search(query: str, regime: str, limit: int | None = None) -> list[dict]:
    """The best articles for a question, from the law that applies."""
    only = models.Filter(must=[models.FieldCondition(key="regime", match=models.MatchAny(any=[regime, "both"]))])
    vector = next(iter(dense().embed([query]))).tolist()
    word = next(iter(sparse().query_embed(plain(query))))
    hits = client().query_points(
        settings().qdrant_collection,
        prefetch=[
            models.Prefetch(query=vector, using="meaning", limit=20, filter=only),
            models.Prefetch(query=models.SparseVector(**word.as_object()), using="words", limit=20, filter=only),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF), limit=20,
    ).points
    best = list(dict.fromkeys(hit.payload["article"] for hit in hits))[:limit or settings().search_results]
    return [articles()[i] for i in best]
