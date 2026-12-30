"""Search in the rulebook. This is the "retrieval" part of RAG (retrieval-augmented generation).

The AI model does not know our procurement rules. So we find the rules that fit a question and
give them to the model. It must quote them, and the guardrails compare the quote with the rule.

Two searches work together (hybrid search):

    meaning       an embedding model turns a text into numbers (a dense vector).
                  Texts with a similar meaning get similar numbers, also in English and Arabic
    exact words   BM25 finds the same words, such as "Commercial Registration" (a sparse vector)

Qdrant is the vector database. It runs both searches and joins the two lists.

    at startup:       data/rules.json -> build_index() -> Qdrant
    during a run:     question -> search_rulebook() -> the best 3 rules
"""

import json
from functools import cache

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from ..config import settings
from ..tracing import recorder

MEANING = "meaning"  # the name of the dense vector in Qdrant
WORDS = "words"  # the name of the sparse vector in Qdrant
CANDIDATES = 10  # how many rules each of the two searches may offer


# ---- Things we load once and keep ----------------------------------------------


@cache
def load_rules() -> dict[str, dict]:
    """Every rule by its id: {"RULE-1": {"title": ..., "text": ...}}"""
    rules = json.loads((settings().data_dir / "rules.json").read_text())
    return {rule["id"]: rule for rule in rules}


@cache
def qdrant() -> QdrantClient:
    return QdrantClient(url=settings().qdrant_url, timeout=30)


@cache
def meaning_model() -> TextEmbedding:
    """The embedding model. The first start downloads it into the state folder."""
    return TextEmbedding(settings().embedding_model, cache_dir=str(settings().state_dir / "models"))


@cache
def words_model() -> SparseTextEmbedding:
    return SparseTextEmbedding("Qdrant/bm25", cache_dir=str(settings().state_dir / "models"))


# ---- Build the index -----------------------------------------------------------


def build_index() -> int:
    """Create the search index from scratch, and return the number of rules in it."""
    collection = settings().qdrant_collection
    rules = list(load_rules().values())

    # Step 1: Write each rule as one text, in both languages
    texts = [f"{rule['title']}. {rule['text']}\n{rule['title_ar']}. {rule['text_ar']}" for rule in rules]

    # Step 2: Turn every text into the two kinds of vectors
    meaning_vectors = list(meaning_model().embed(texts))
    word_vectors = list(words_model().embed(texts))

    # Step 3: Create an empty collection. A collection in Qdrant is like a table
    if qdrant().collection_exists(collection):
        qdrant().delete_collection(collection)
    vector_size = len(meaning_vectors[0])
    qdrant().create_collection(
        collection,
        vectors_config={MEANING: models.VectorParams(size=vector_size, distance=models.Distance.COSINE)},
        sparse_vectors_config={WORDS: models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )

    # Step 4: Save the vectors. We save only the id of the rule with them, because we have the text ourselves
    points = []
    for rule, meaning_vector, word_vector in zip(rules, meaning_vectors, word_vectors, strict=True):
        vectors = {MEANING: meaning_vector.tolist(), WORDS: models.SparseVector(**word_vector.as_object())}
        points.append(models.PointStruct(id=rule["number"], payload={"rule": rule["id"]}, vector=vectors))
    qdrant().upsert(collection, points=points, wait=True)
    return len(points)


def index_exists() -> bool:
    return qdrant().collection_exists(settings().qdrant_collection)


# ---- Search ----------------------------------------------------------------------


def search_rulebook(question: str) -> list[dict]:
    """The best rules for a question, in English or Arabic. The search_rules tool uses this.

    Example: search_rulebook("How much of the work can a partner do?")[0]["id"] is "RULE-3"
    """
    how_we_search = {
        "collection": settings().qdrant_collection,
        "search": f"hybrid: meaning (dense vectors) and exact words (BM25), {CANDIDATES} candidates each",
        "embedding_model": settings().embedding_model,
        "score": "reciprocal rank fusion: it shows the order, not a percentage",
    }
    with recorder.record_step(
        "RAG · hybrid search in the rulebook", "retriever", {"query": question}, metadata=how_we_search
    ) as step:
        found_rules = []
        # Langfuse hides the scores of a list of texts. So we record one field for each rule.
        shown = {}
        for place, hit in enumerate(_ask_qdrant(question), start=1):
            rule = load_rules()[hit.payload["rule"]]
            found_rules.append(rule)
            shown[f"{place}. {rule['id']}"] = {
                "score": round(hit.score, 4),
                "title": rule["title"],
                "text": rule["text"],
            }
        step.update(output=shown)
    return found_rules


def _ask_qdrant(question: str) -> list[models.ScoredPoint]:
    # Step 1: Turn the question into the same two kinds of vectors as the rules
    meaning_vector = next(iter(meaning_model().embed([question]))).tolist()
    word_vector = next(iter(words_model().query_embed(question)))

    # Step 2: Search twice, and join the two lists by rank. RRF (reciprocal rank fusion) gives a
    # high place to a rule that is near the top of both lists.
    answer = qdrant().query_points(
        settings().qdrant_collection,
        prefetch=[
            models.Prefetch(query=meaning_vector, using=MEANING, limit=CANDIDATES),
            models.Prefetch(query=models.SparseVector(**word_vector.as_object()), using=WORDS, limit=CANDIDATES),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=settings().search_results,
    )
    return answer.points
