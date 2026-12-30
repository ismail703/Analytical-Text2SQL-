import json
import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models

from app.config import settings
from app.tracing import invoke_model, observation

COLLECTIONS = {"schema": "schema_descriptions", "values": "unique_values", "examples": "sql_examples"}
client = QdrantClient(url=settings.qdrant_url)


def _embeddings():
    from langchain_ollama import OllamaEmbeddings
    return OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url)


def _asset_points():
    root = Path(settings.assets_dir)
    tables = [{"text": path.read_text(encoding="utf-8"), "table": path.stem} for path in sorted((root / "tables").glob("*.md"))]
    values = json.loads((root / "unique_values.json").read_text(encoding="utf-8"))
    examples = json.loads((root / "few_shot_examples.json").read_text(encoding="utf-8"))
    return {
        COLLECTIONS["schema"]: tables,
        COLLECTIONS["values"]: [{"text": f"{v['table']}.{v['column']} = {v['value']}", **v} for v in values],
        COLLECTIONS["examples"]: [{"text": f"Question: {e['question']}\nSQL: {e['query']}", **e} for e in examples],
    }


def index_assets():
    import time
    import requests

    ollama_url = settings.ollama_base_url.rstrip("/")
    for _ in range(60):
        try:
            response = requests.get(f"{ollama_url}/api/tags", timeout=3)
            response.raise_for_status()
            installed = {model["name"] for model in response.json().get("models", [])}
            if settings.embedding_model in installed or f"{settings.embedding_model}:latest" in installed:
                break
        except Exception:
            pass
        time.sleep(2)
    else:
        raise RuntimeError(f"Ollama model {settings.embedding_model} is not available. Run: ollama pull {settings.embedding_model}")

    embedding = _embeddings()
    for collection, docs in _asset_points().items():
        if not docs:
            continue
        vectors = embedding.embed_documents([doc["text"] for doc in docs])
        if client.collection_exists(collection):
            client.delete_collection(collection)
        client.create_collection(collection, vectors_config=models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE))
        client.upsert(collection, points=[models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{collection}:{doc['text']}")), vector=vector, payload=doc) for doc, vector in zip(docs, vectors)])


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    return []


def _search(collection: str, query: str, limit: int = 4) -> list[dict]:
    vector = _embeddings().embed_query(query)
    hits = client.query_points(collection_name=collection, query=vector, limit=limit, with_payload=True).points
    results = []
    for hit in hits:
        payload = hit.payload or {}
        text = payload.get("text")
        if not text:
            continue
        results.append({"id": str(hit.id), "text": text, "score": round(float(hit.score), 6), "metadata": {key: value for key, value in payload.items() if key != "text"}})
    return results


def _collect(collection: str, queries: list[str], limit: int, cap: int, trace_id: str | None = None) -> str:
    queries = queries[:8]
    with observation("qdrant_retrieval", as_type="retriever", input={"collection": collection, "queries": queries, "top_k": limit, "cap": cap}, metadata={"collection": collection, "top_k": limit, "cap": cap}, trace_id=trace_id) as span:
        seen: dict[str, dict] = {}
        for query in queries:
            for hit in _search(collection, query, limit):
                existing = seen.get(hit["text"])
                if existing is None or hit["score"] > existing["score"]:
                    seen[hit["text"]] = {**hit, "matched_query": query}
        ranked = sorted(seen.values(), key=lambda item: item["score"], reverse=True)[:cap]
        span.update(
            output={
                "collection": collection,
                "top_k": limit,
                "kept": len(ranked),
                "documents": [
                    {"id": doc["id"], "text": doc["text"][:1500], "score": doc["score"], "metadata": doc["metadata"], "matched_query": doc.get("matched_query")}
                    for doc in ranked
                ],
            },
            metadata={"collection": collection, "top_k": limit, "cap": cap, "query_count": len(queries), "retrieved_documents": len(seen), "kept_documents": len(ranked)},
        )
    return "\n\n".join(doc["text"] for doc in ranked)


def generate_vect_db_queries(model, question: str, task: str, results: list[dict], trace_id: str | None = None, model_name: str | None = None) -> dict[str, list[str]]:
    from langchain_core.messages import HumanMessage, SystemMessage
    from app.models import VectorDBQueries
    from app.prompts import VECTOR_DECOMPOSITION

    response = invoke_model(
        model,
        [
            SystemMessage(content=VECTOR_DECOMPOSITION),
            HumanMessage(content=json.dumps({"question": question, "task": task, "dependency_results": results}, default=str)),
        ],
        trace_id=trace_id,
        model_name=model_name,
        trace_name="decomposition_llm",
    )
    try:
        text = str(response.content).strip()
        start = min(index for index in (text.find("{"), text.find("[")) if index != -1)
        payload = json.loads(text[start:max(text.rfind("}"), text.rfind("]")) + 1])
        items = payload if isinstance(payload, list) else [payload]
        decomposition = VectorDBQueries(
            schema_queries=_strings([item.get("schema_queries", item.get("schema")) for item in items if isinstance(item, dict)]),
            value=_strings([item.get("value") for item in items if isinstance(item, dict)]),
            example=_strings([item.get("example") for item in items if isinstance(item, dict)]),
        )
    except Exception:
        decomposition = VectorDBQueries()

    schema_queries = decomposition.schema_queries or [f"Schema for {task}"]
    value_queries = decomposition.value or [f"Categorical values for {task}"]
    example_queries = decomposition.example or [f"{question} SQL example"]

    return {"schema": schema_queries, "value": value_queries, "example": example_queries}


def retrieve_schema(queries: dict[str, list[str]], trace_id: str | None = None) -> list[str]:
    text = _collect(COLLECTIONS["schema"], queries.get("schema", []), 3, 6, trace_id=trace_id)
    return ["SCHEMA\n" + text] if text else []


def retrieve_values(queries: dict[str, list[str]], trace_id: str | None = None) -> list[str]:
    text = _collect(COLLECTIONS["values"], queries.get("value", []), 5, 12, trace_id=trace_id)
    return ["VALUES\n" + text] if text else []


def retrieve_examples(queries: dict[str, list[str]], trace_id: str | None = None) -> list[str]:
    text = _collect(COLLECTIONS["examples"], queries.get("example", []), 2, 4, trace_id=trace_id)
    return ["EXAMPLES\n" + text] if text else []
