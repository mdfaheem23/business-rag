"""Ragas evaluation. Run from the project root: uv run python -m business_rag.backend.ragas

Groq's free plan allows about 100 requests a day per model, and scoring 20 questions takes
a few hundred judge calls. So the run saves every answer and score to src/evals/progress.json
as it goes. When the daily limit is hit it stops; run it again the next day and it picks up
where it left off. results.csv is written once every question has all its scores.
"""
import asyncio, csv, inspect, json, os, sys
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
PROGRESS = EVALS / "progress.json"
load_dotenv(ROOT / ".env")

# The judge must NOT be the guardrails model (openai/gpt-oss-120b in src/config/config.yml):
# each Groq model has its own daily quota, so a separate judge can't use up the live site's.
JUDGE_MODEL = os.environ.get("EVAL_JUDGE_MODEL", "openai/gpt-oss-20b")
judge = llm_factory(JUDGE_MODEL, client=AsyncOpenAI(
    api_key=os.environ["GROQ_API_KEY"], base_url="https://api.groq.com/openai/v1"))

METRICS = [Faithfulness(llm=judge),
           ContextPrecision(llm=judge),
           ContextRecall(llm=judge),
           AnswerRelevancy(llm=judge, embeddings=HuggingFaceEmbeddings(model="BAAI/bge-small-en-v1.5"))]
NAMES = [m.name for m in METRICS]


class Off:  # replaces the Redis cache and Postgres log, so evals leave no trace
    def get(self, *a): return None
    def set(self, *a): pass
    def log(self, *a): pass


class DailyLimit(Exception):
    """Groq's per-day quota is used up: stop now and resume tomorrow."""


def is_daily_limit(e):
    text = str(e)
    for cause in (e.__cause__, e.__context__):  # ragas wraps the Groq error
        if cause is not None:
            text += str(cause)
    return "per day" in text or "RPD" in text or "TPD" in text


def key(row):  # a changed question or reference gets answered and scored again
    return f"{row['access']}|{row['question']}|{row['reference']}"


def load_progress():
    return json.loads(PROGRESS.read_text()) if PROGRESS.exists() else {}


def save_progress(progress):
    PROGRESS.write_text(json.dumps(progress, indent=2, ensure_ascii=False))


def answer_all(rows, progress):
    todo = [r for r in rows if "answer" not in progress.get(key(r), {})]
    if not todo:
        return
    embedder, store = Embedder(), VectorStore(path=str(ROOT / "qdrant_db"))
    rag = RAG(store, embedder, Off(), Off())
    try:
        for r in todo:
            print("answering:", r["question"], flush=True)
            hits = store.search(r["question"], embedder.embed_query(r["question"]), access=r["access"]) or []
            try:
                answer = rag.ask("eval", r["question"], r["access"])
            except Exception as e:
                if is_daily_limit(e) or "429" in str(e):
                    raise DailyLimit(e) from e
                raise
            progress[key(r)] = {"contexts": [h["embed_text"] for h in hits], "answer": answer, "scores": {}}
            save_progress(progress)
    finally:
        store.client.close()


async def score(metric, args):
    """One metric for one question. Retries the per-minute limit and bad JSON; None if it can't be scored."""
    for _ in range(8):
        try:
            return round((await metric.ascore(**args)).value, 3)
        except Exception as e:
            if is_daily_limit(e):
                raise DailyLimit(e) from e
            if "429" not in str(e) and "RateLimit" not in str(e) and "JSON" not in str(e):
                print("  failed:", str(e)[:150], flush=True)
                return None
            await asyncio.sleep(15)
    raise DailyLimit("still rate limited after 2 minutes of retries")


async def score_all(rows, progress):
    for r in rows:
        saved = progress[key(r)]
        args = dict(user_input=r["question"], response=saved["answer"],
                    retrieved_contexts=saved["contexts"], reference=r["reference"])
        for m in METRICS:
            if m.name in saved["scores"]:
                continue
            print(f"scoring {m.name}:", r["question"], flush=True)
            wanted = {k: v for k, v in args.items() if k in inspect.signature(m.ascore).parameters}
            saved["scores"][m.name] = await score(m, wanted)  # None (couldn't score) is saved too, so it isn't retried
            save_progress(progress)


def write_results(rows, progress):
    with open(EVALS / "results.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, ["access", "question", "answer", "reference", *NAMES])
        writer.writeheader()
        for r in rows:
            saved = progress[key(r)]
            writer.writerow({**{k: r[k] for k in ("access", "question", "reference")},
                             "answer": saved["answer"], **saved["scores"]})
    for n in NAMES:
        values = [progress[key(r)]["scores"][n] for r in rows if progress[key(r)]["scores"][n] is not None]
        print(f"{n:18} {sum(values) / len(values):.3f}" if values else f"{n:18} n/a")


def main():
    rows = json.loads((EVALS / "eval_set.json").read_text())
    progress = load_progress()
    try:
        answer_all(rows, progress)
        asyncio.run(score_all(rows, progress))
    except DailyLimit as e:
        done = sum(len(progress.get(key(r), {}).get("scores", {})) for r in rows)
        print(f"\nGroq's daily limit reached ({str(e)[:120]}).")
        print(f"Saved {done}/{len(rows) * len(NAMES)} scores to {PROGRESS.relative_to(ROOT)}. Run again tomorrow to continue.")
        sys.exit(1)
    write_results(rows, progress)


if __name__ == "__main__":
    main()
