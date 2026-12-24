"""Ragas evaluation. Run from the project root: uv run python -m business_rag.backend.ragas"""
import asyncio, csv, inspect, json, os
from pathlib import Path
from dotenv import load_dotenv
from openai import AsyncOpenAI
from ragas.llms import llm_factory
from ragas.embeddings import HuggingFaceEmbeddings
from ragas.metrics.collections import Faithfulness, AnswerRelevancy, ContextPrecision, ContextRecall
from business_rag.backend.embedding import Embedder
from business_rag.backend.vector_store import VectorStore
from business_rag.backend.rag import RAG

ROOT = Path(__file__).resolve().parents[3]
EVALS = ROOT / "src" / "evals"
load_dotenv(ROOT / ".env")

judge = llm_factory("openai/gpt-oss-120b", client=AsyncOpenAI(
    api_key=os.environ["GROQ_API_KEY"], base_url="https://api.groq.com/openai/v1"))

METRICS = [Faithfulness(llm=judge), 
           ContextPrecision(llm=judge), 
           ContextRecall(llm=judge),
           AnswerRelevancy(llm=judge, embeddings=HuggingFaceEmbeddings(model="BAAI/bge-small-en-v1.5"))]


class Off:  # replaces the Redis cache and Postgres log, so evals leave no trace
    def get(self, *a): return None
    def set(self, *a): pass
    def log(self, *a): pass


def answer_all(rows):
    embedder, store = Embedder(), VectorStore(path=str(ROOT / "qdrant_db"))
    rag = RAG(store, embedder, Off(), Off())
    for r in rows:
        hits = store.search(r["question"], embedder.embed_query(r["question"]), access=r["access"]) or []
        r["contexts"] = [h["embed_text"] for h in hits]
        r["answer"] = rag.ask("eval", r["question"], r["access"])
    store.client.close()
    return rows


async def retry(call):  # Groq free tier: ~8k tokens/min and the odd bad-JSON reply, so wait and retry
    for _ in range(8):
        try:
            return round((await call()).value, 3)
        except Exception as e:
            if "429" not in str(e) and "JSON" not in str(e):
                print("  failed:", str(e)[:150])
                return None
            await asyncio.sleep(15)


async def score_all(rows):
    for r in rows:
        print("scoring:", r["question"])
        args = dict(user_input=r["question"], response=r["answer"],
                    retrieved_contexts=r["contexts"], reference=r["reference"])
        for m in METRICS:  # give each metric only the arguments it accepts
            wanted = {k: v for k, v in args.items() if k in inspect.signature(m.ascore).parameters}
            r[m.name] = await retry(lambda: m.ascore(**wanted))
    return rows


if __name__ == "__main__":
    rows = asyncio.run(score_all(answer_all(json.loads((EVALS / "eval_set.json").read_text()))))
    names = [m.name for m in METRICS]
    with open(EVALS / "results.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, ["access", "question", "answer", "reference", *names], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    for n in names:
        values = [r[n] for r in rows if r[n] is not None]
        print(f"{n:18} {sum(values) / len(values):.3f}" if values else f"{n:18} n/a")
