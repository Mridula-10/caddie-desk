"""Step 15-1: the Caddie Desk HTTP API (FastAPI).

Run:   uvicorn src.api:app --port 8000
Try:   open http://127.0.0.1:8000/docs in the browser
"""
import threading
import time
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from openai import RateLimitError
from pydantic import BaseModel, Field

from src.ask import ask
from src.db import connect
from src.embed import embed_query
from src.rerank import score
from src.text_to_sql import schema_card

RATE_LIMIT = 5            # questions ...
RATE_WINDOW = 60          # ... per 60 seconds, per client
CACHE_SIZE = 200          # answers kept in memory
CACHE_TTL = 3600          # seconds an answer stays cached

_cache = OrderedDict()                 # normalised question -> (time, response dict)
_hits = defaultdict(deque)             # client address -> times of recent requests
_state_lock = threading.Lock()         # protects _cache and _hits
_ask_lock = threading.Lock()           # one question at a time (laptop CPU)


@asynccontextmanager
async def lifespan(app):
    embed_query("warm up")             # load the models once, at start
    score("warm up", ["warm up"])
    schema_card()
    yield


app = FastAPI(title="Caddie Desk", version="1.0",
              description="Golf helpdesk: answers with citations, or refuses honestly.",
              lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)


class Source(BaseModel):
    n: int
    course: str
    doc_type: str
    heading: str | None = None
    origin: str | None = None
    url: str | None = None


class Answer(BaseModel):
    question: str
    answer: str
    route: str
    refused: bool
    layer: str | None = None
    sources: list[Source] = []
    sql: str | None = None
    cached: bool = False       
    conflict: bool = False   
    ms: int


def allowed(client):
    """Sliding-window rate limit: at most RATE_LIMIT requests per RATE_WINDOW seconds."""
    now = time.monotonic()
    with _state_lock:
        q = _hits[client]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return False
        q.append(now)
        return True


def cache_get(key):
    with _state_lock:
        item = _cache.get(key)
        if item and time.monotonic() - item[0] < CACHE_TTL:
            _cache.move_to_end(key)
            return item[1]
        _cache.pop(key, None)
        return None


def cache_put(key, value):
    with _state_lock:
        _cache[key] = (time.monotonic(), value)
        _cache.move_to_end(key)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)


def to_response(question, r, ms):
    return {
        "question": question, "answer": r["answer"] or "", "route": r["route"],
        "refused": r["refused"], "layer": r.get("layer"),
        "sources": [{"n": s["n"], "course": s["course"], "doc_type": s["doc_type"],
                     "heading": s.get("heading"), "origin": s.get("origin"),
                     "url": s.get("url")} for s in r.get("sources", [])],
        "sql": r.get("sql"), "cached": False, "ms": ms, "conflict": bool(r.get("conflict")),
    }


@app.get("/health")
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok", "database": "ok"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"database unavailable: {type(e).__name__}")


@app.post("/ask", response_model=Answer)
def ask_endpoint(body: Question, request: Request):
    client = request.client.host if request.client else "unknown"
    if not allowed(client):
        raise HTTPException(status_code=429,
                            detail=f"Too many questions: max {RATE_LIMIT} per minute.")

    question = body.question.strip()
    key = " ".join(question.lower().split())
    hit = cache_get(key)
    if hit:
        return {**hit, "cached": True, "ms": 0}

    t0 = time.perf_counter()
    try:
        with _ask_lock:
            r = ask(question)
    except RateLimitError:
        raise HTTPException(status_code=503,
                            detail="The language model's daily quota is used up. Try again later.")
    response = to_response(question, r, round((time.perf_counter() - t0) * 1000))
    cache_put(key, response)
    return response