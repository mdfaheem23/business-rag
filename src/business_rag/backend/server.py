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
import os
import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from business_rag.backend.auth import create_token,current_user,hasher

SRC_DIR = Path(__file__).resolve().parents[2]      # .../src
PROJECT_ROOT = SRC_DIR.parent
ROLES = {p.name for p in (SRC_DIR / "data").iterdir() if p.is_dir()}   # roles = folders in src/data

@asynccontextmanager
async def lifespan(app: FastAPI):
    vector_db = None
    ledger = None
    cache = None
    memory_conn = None

    try:
        embedder = Embedder()
        vector_db = VectorStore(path=str(PROJECT_ROOT / "qdrant_db"))
        ledger = Ledger()
        cache = Cache()
        # Conversation memory, saved in Postgres so it survives restarts
        memory_conn = psycopg.connect(os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/business_rag"),
                                      autocommit=True, prepare_threshold=0, row_factory=dict_row)
        checkpointer = PostgresSaver(memory_conn)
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
        if ledger is not None:
            ledger.conn.close()
        if memory_conn is not None:
            memory_conn.close()
        if vector_db is not None:
            vector_db.client.close()

app = FastAPI(lifespan=lifespan)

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
def login(request:Request,body:LoginRequest):
    user = request.app.state.ledger.get_user(body.name)
    if not user or not hasher.verify(body.password,user["password_hash"]):
        raise HTTPException(401,"Wrong name or password")
    return {"access_token":create_token(user["id"],user["role"]),"role":user["role"]}


@app.post("/register")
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
def chat(request:Request,body:Chat,user:dict=Depends(current_user)):
    answer = request.app.state.rag.ask(user["user_id"],body.message,user["role"],body.thread_id)
    return {"answer":answer}
