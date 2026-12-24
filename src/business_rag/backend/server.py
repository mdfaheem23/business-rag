from fastapi import FastAPI,Request,Depends,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager
from business_rag.backend.vector_store import VectorStore
from business_rag.backend.embedding import Embedder
from business_rag.backend.ledger import Ledger
from business_rag.backend.cache import Cache
from business_rag.backend.rag import RAG
from business_rag.backend.documents import DocumentLoader
from pathlib import Path
import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from business_rag.backend.db import make_pool
from business_rag.backend.auth import create_token,current_user,hasher,SECRET
import jwt
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

SRC_DIR = Path(__file__).resolve().parents[2]      # .../src
PROJECT_ROOT = SRC_DIR.parent
ROLES = {p.name for p in (SRC_DIR / "data").iterdir() if p.is_dir()}   # roles = folders in src/data

@asynccontextmanager
async def lifespan(app: FastAPI):
    vector_db = None
    ledger = None
    cache = None
    pool = None

    try:
        embedder = Embedder()
        vector_db = VectorStore(path=str(PROJECT_ROOT / "qdrant_db"))
        pool = make_pool()     # Postgres connections, shared by the ledger and conversation memory
        ledger = Ledger(pool)
        cache = Cache()
        # Conversation memory, saved in Postgres so it survives restarts
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()   # creates its tables the first time
        docs = DocumentLoader().documents(str(SRC_DIR),skip=vector_db.stored_files())
        
        if docs:
                vector_db.upsert(embedder.embed(docs))
        rag = RAG(vector_db,embedder,ledger,cache,checkpointer=checkpointer)
        app.state.rag = rag
        app.state.ledger = ledger
        yield

    finally:
        if cache is not None:
            cache.r.close()
        if pool is not None:
            pool.close()
        if vector_db is not None:
            vector_db.client.close()

app = FastAPI(lifespan=lifespan)

# ---- Rate limits ----
# A public link means anyone can call the API: limit password guessing on /login,
# and protect the Groq quota on /chat. Counts are kept in memory and reset on restart.
def user_or_ip(request: Request):
    """Count per logged-in user (from the token); fall back to the visitor's IP."""
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    try:
        return "user:" + jwt.decode(token, SECRET, ["HS256"])["sub"]
    except jwt.PyJWTError:
        return "ip:" + get_remote_address(request)

limiter = Limiter(key_func=get_remote_address)   # default: per visitor IP
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)   # answers 429 Too Many Requests

origins = ["http://localhost:5173",
           "http://localhost:6379"]

app.add_middleware(CORSMiddleware,
                   allow_origins=origins,
                   allow_headers=["*"],
                   allow_credentials=True,
                   allow_methods=["*"])


@app.get("/")
def setup():
    return {"message":"Server started"}

class LoginRequest(BaseModel):
    name : str
    password : str

class RegisterRequest(BaseModel):
    name : str
    password : str
    role : str

class Chat(BaseModel):
    message:str
    thread_id:str | None = Field(None, max_length=64)   # one per conversation; the frontend makes a new one for "New chat"

@app.post("/login")
@limiter.limit("5/minute")                        # per IP: slows down password guessing
def login(request:Request,body:LoginRequest):
    user = request.app.state.ledger.get_user(body.name)
    if not user or not hasher.verify(body.password,user["password_hash"]):
        raise HTTPException(401,"Wrong name or password")
    return {"access_token":create_token(user["id"],user["role"]),"role":user["role"]}


@app.post("/register")
@limiter.limit("10/hour", key_func=user_or_ip)
def register(request:Request,body:RegisterRequest,user:dict=Depends(current_user)):
    if user["role"] != "Management":
        raise HTTPException(403,"Only Management can create users")
    if body.role not in ROLES:
        raise HTTPException(400,f"Role must be one of {sorted(ROLES)}")
    try:
        request.app.state.ledger.create_user(body.name,hasher.hash(body.password),body.role)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409,"User already exists")
    return {"created":body.name,"role":body.role}


@app.post("/chat")
@limiter.limit("20/hour", key_func=user_or_ip)    # per user: each question costs Groq tokens
def chat(request:Request,body:Chat,user:dict=Depends(current_user)):
    answer = request.app.state.rag.ask(user["user_id"],body.message,user["role"],body.thread_id)
    return {"answer":answer}
