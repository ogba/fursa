"""Search in the rulebook. This is the "retrieval" part of RAG (retrieval-augmented generation).

The AI model does not know our procurement rules. So we find the rules that fit a question and
give them to the model. It must quote them, and the guardrails compare the quote with the rule.

Two searches work together (hybrid search):

    meaning       an embedding model turns a text into numbers (a dense vector).
                  Texts with a similar meaning get similar numbers, also in English and Arabic
    exact words   BM25 finds the same words, such as "Commercial Registration" (a sparse vector)

Qdrant is the vector database. It runs both searches and joins the two lists.

    at startup:       data/rules.json -> build_index() -> Qdrant
    during the work:  question -> search_rulebook() -> the best 3 rules

setup.py builds the index. The tool search_rules (mcp/tools.py) searches in it.
"""

import json
from functools import cache

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from ..config import settings
from ..tracing import recorder

MEANING_VECTOR_NAME = "meaning"  # the name of the dense vector in Qdrant
EXACT_WORDS_VECTOR_NAME = "words"  # the name of the sparse vector in Qdrant
CANDIDATES_PER_SEARCH = 10  # how many rules each of the two searches may offer


# ---- Things we load once and keep ----------------------------------------------


@cache
def load_rules() -> dict[str, dict]:
    """Every rule by its id: {"RULE-1": {"title": ..., "text": ...}}"""
    rules_by_id = {}
    for rule in json.loads((settings().data_dir / "rules.json").read_text()):
        rules_by_id[rule["id"]] = rule
    return rules_by_id


@cache
def get_qdrant_client() -> QdrantClient:
    """The connection to the vector database."""
    return QdrantClient(url=settings().qdrant_url, timeout=30)


@cache
def get_meaning_model() -> TextEmbedding:
    """The embedding model. The first start downloads it into the state folder."""
    return TextEmbedding(settings().embedding_model, cache_dir=str(settings().state_dir / "models"))


@cache
def get_exact_words_model() -> SparseTextEmbedding:
    """BM25: it counts words. A rare word in both texts counts more than a common one."""
    return SparseTextEmbedding("Qdrant/bm25", cache_dir=str(settings().state_dir / "models"))


# ---- Build the index -----------------------------------------------------------


def build_index() -> int:
    """Create the search index from scratch, and return the number of rules in it."""
    collection_name = settings().qdrant_collection
    rules = list(load_rules().values())

    # Step 1: Write each rule as one text, in both languages
    rule_texts = []
    for rule in rules:
        rule_texts.append(f"{rule['title']}. {rule['text']}\n{rule['title_ar']}. {rule['text_ar']}")

    # Step 2: Turn every text into the two kinds of vectors
    meaning_vectors = list(get_meaning_model().embed(rule_texts))
    exact_words_vectors = list(get_exact_words_model().embed(rule_texts))

    # Step 3: Create an empty collection. A collection in Qdrant is like a table
    qdrant_client = get_qdrant_client()
    if qdrant_client.collection_exists(collection_name):
        qdrant_client.delete_collection(collection_name)
    vector_size = len(meaning_vectors[0])
    qdrant_client.create_collection(
        collection_name,
        vectors_config={MEANING_VECTOR_NAME: models.VectorParams(size=vector_size, distance=models.Distance.COSINE)},
        sparse_vectors_config={EXACT_WORDS_VECTOR_NAME: models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )

    # Step 4: Save the vectors. We save only the id of the rule with them, because we have the text ourselves
    # zip() goes through the three lists together: rule 1 with its two vectors, then rule 2...
    qdrant_points = []
    for rule, meaning_vector, exact_words_vector in zip(rules, meaning_vectors, exact_words_vectors, strict=True):
        vectors = {
            MEANING_VECTOR_NAME: meaning_vector.tolist(),
            EXACT_WORDS_VECTOR_NAME: models.SparseVector(**exact_words_vector.as_object()),
        }
        qdrant_points.append(models.PointStruct(id=rule["number"], payload={"rule": rule["id"]}, vector=vectors))
    qdrant_client.upsert(collection_name, points=qdrant_points, wait=True)
    return len(qdrant_points)


def index_exists() -> bool:
    """For the health check in api/system.py."""
    return get_qdrant_client().collection_exists(settings().qdrant_collection)


# ---- Search ----------------------------------------------------------------------


def search_rulebook(question: str) -> list[dict]:
    """The best rules for a question, in English or Arabic. The search_rules tool uses this.

    Example: search_rulebook("How much of the work can a partner do?")[0]["id"] is "RULE-3"
    """
    search_details = {
        "collection": settings().qdrant_collection,
        "search": f"hybrid: meaning (dense vectors) and exact words (BM25), {CANDIDATES_PER_SEARCH} candidates each",
        "embedding_model": settings().embedding_model,
        "score": "reciprocal rank fusion: it shows the order, not a percentage",
    }
    with recorder.record_step(
        "RAG · hybrid search in the rulebook", "retriever", {"query": question}, metadata=search_details
    ) as trace_step:
        found_rules = []
        # Langfuse hides the scores of a list of texts. So we record one field for each rule.
        trace_output = {}
        for rank, search_match in enumerate(_search_qdrant(question), start=1):
            rule = load_rules()[search_match.payload["rule"]]
            found_rules.append(rule)
            trace_output[f"{rank}. {rule['id']}"] = {
                "score": round(search_match.score, 4),
                "title": rule["title"],
                "text": rule["text"],
            }
        trace_step.update(output=trace_output)
    return found_rules


def _search_qdrant(question: str) -> list[models.ScoredPoint]:
    """The best matches from Qdrant, the best one first. Each match has a score and the id of a rule."""
    # Step 1: Turn the question into the same two kinds of vectors as the rules.
    # The models answer with one vector for each text. We have one text, so we take the first vector
    meaning_vector = list(get_meaning_model().embed([question]))[0].tolist()
    exact_words_vector = list(get_exact_words_model().query_embed(question))[0]

    # Step 2: Search twice, and join the two lists by rank. RRF (reciprocal rank fusion) gives a
    # high place to a rule that is near the top of both lists.
    search_result = get_qdrant_client().query_points(
        settings().qdrant_collection,
        prefetch=[
            models.Prefetch(query=meaning_vector, using=MEANING_VECTOR_NAME, limit=CANDIDATES_PER_SEARCH),
            models.Prefetch(
                query=models.SparseVector(**exact_words_vector.as_object()),
                using=EXACT_WORDS_VECTOR_NAME,
                limit=CANDIDATES_PER_SEARCH,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=settings().search_results,
    )
    return search_result.points
